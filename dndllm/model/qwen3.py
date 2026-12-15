"""Our model: a GPT-style decoder in the Qwen3 layout.

Each layer lets every token look back at the tokens before it (attention), then processes each
token on its own (feed-forward). Parameter names are Hugging Face's Qwen3 names, so the tests
can compare with the reference and the export can use the standard name map.
"""

from __future__ import annotations

import math
from collections.abc import Collection

import torch
import torch.nn.functional as F
from torch import nn

from dndllm.model.config import NORM_EPS, ModelConfig

INIT_STD = 0.02


def rotary_table(cfg: ModelConfig) -> tuple[torch.Tensor, torch.Tensor]:
    """(cos, sin) of every position's rotation angles, each (context, head width)."""
    half = torch.arange(0, cfg.head_width, 2).float() / cfg.head_width
    angles = torch.outer(torch.arange(cfg.context).float(), cfg.rope_theta**-half)
    angles = torch.cat((angles, angles), dim=-1)
    return angles.cos(), angles.sin()


def rotate(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """Turn each query or key by its position's angles: how the model knows word order."""
    a, b = x.chunk(2, dim=-1)
    return x * cos + torch.cat((-b, a), dim=-1) * sin


class LayerCache:
    """The keys and values one layer already worked out, while answering."""

    def __init__(self) -> None:
        self.k: torch.Tensor | None = None
        self.v: torch.Tensor | None = None

    @property
    def length(self) -> int:
        return 0 if self.k is None else self.k.shape[2]

    def add(self, k: torch.Tensor, v: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        if self.k is not None:
            k, v = torch.cat((self.k, k), dim=2), torch.cat((self.v, v), dim=2)
        self.k, self.v = k, v
        return k, v


class Attention(nn.Module):
    def __init__(self, cfg: ModelConfig) -> None:
        super().__init__()
        self.head_width = cfg.head_width
        self.q_proj = nn.Linear(cfg.width, cfg.width, bias=False)
        self.k_proj = nn.Linear(cfg.width, cfg.width, bias=False)
        self.v_proj = nn.Linear(cfg.width, cfg.width, bias=False)
        self.o_proj = nn.Linear(cfg.width, cfg.width, bias=False)
        # QK-norm: keeps queries and keys from growing until attention saturates (loss spikes)
        self.q_norm = nn.RMSNorm(cfg.head_width, eps=NORM_EPS)
        self.k_norm = nn.RMSNorm(cfg.head_width, eps=NORM_EPS)

    def forward(
        self,
        x: torch.Tensor,
        cos: torch.Tensor,
        sin: torch.Tensor,
        cache: LayerCache | None = None,
    ) -> torch.Tensor:
        batch, length, width = x.shape
        heads = (batch, length, -1, self.head_width)
        q = self.q_norm(self.q_proj(x).view(heads)).transpose(1, 2)
        k = self.k_norm(self.k_proj(x).view(heads)).transpose(1, 2)
        v = self.v_proj(x).view(heads).transpose(1, 2)
        q, k = rotate(q, cos, sin).to(v.dtype), rotate(k, cos, sin).to(v.dtype)
        causal = True
        if cache is not None:
            causal = cache.length == 0  # later, one token at a time: it may look at all before it
            k, v = cache.add(k, v)
        out = F.scaled_dot_product_attention(q, k, v, is_causal=causal)
        return self.o_proj(out.transpose(1, 2).reshape(batch, length, width))


class FeedForward(nn.Module):
    def __init__(self, cfg: ModelConfig) -> None:
        super().__init__()
        self.gate_proj = nn.Linear(cfg.width, cfg.ff_width, bias=False)
        self.up_proj = nn.Linear(cfg.width, cfg.ff_width, bias=False)
        self.down_proj = nn.Linear(cfg.ff_width, cfg.width, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.down_proj(F.silu(self.gate_proj(x)) * self.up_proj(x))


class Layer(nn.Module):
    def __init__(self, cfg: ModelConfig) -> None:
        super().__init__()
        self.input_layernorm = nn.RMSNorm(cfg.width, eps=NORM_EPS)
        self.self_attn = Attention(cfg)
        self.post_attention_layernorm = nn.RMSNorm(cfg.width, eps=NORM_EPS)
        self.mlp = FeedForward(cfg)

    def forward(
        self,
        x: torch.Tensor,
        cos: torch.Tensor,
        sin: torch.Tensor,
        cache: LayerCache | None = None,
    ) -> torch.Tensor:
        x = x + self.self_attn(self.input_layernorm(x), cos, sin, cache)
        return x + self.mlp(self.post_attention_layernorm(x))


class Decoder(nn.Module):
    def __init__(self, cfg: ModelConfig) -> None:
        super().__init__()
        self.context = cfg.context
        self.embed_tokens = nn.Embedding(cfg.vocab_size, cfg.width)
        self.layers = nn.ModuleList(Layer(cfg) for _ in range(cfg.layers))
        self.norm = nn.RMSNorm(cfg.width, eps=NORM_EPS)
        cos, sin = rotary_table(cfg)
        self.register_buffer("cos", cos, persistent=False)
        self.register_buffer("sin", sin, persistent=False)

    def forward(self, ids: torch.Tensor, cache: list[LayerCache] | None = None) -> torch.Tensor:
        start = cache[0].length if cache else 0
        if start and ids.shape[1] != 1:
            raise ValueError("after the first read, a cache takes one token at a time")
        end = start + ids.shape[1]
        if end > self.context:
            raise ValueError(f"the input has {end} tokens, the context holds {self.context}")
        x = self.embed_tokens(ids)
        for i, layer in enumerate(self.layers):
            x = layer(x, self.cos[start:end], self.sin[start:end], cache[i] if cache else None)
        return self.norm(x)


class Qwen3(nn.Module):
    """Token ids (batch, length) → next-token scores (batch, length, vocabulary)."""

    def __init__(self, cfg: ModelConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self.model = Decoder(cfg)
        self._init_weights()

    def _init_weights(self) -> None:
        """Small random weights; smaller still where a layer adds to the running sum, so the
        sum keeps its size however many layers there are. Norms keep their default of 1."""
        for name, p in self.named_parameters():
            if p.dim() == 2:
                adds = name.endswith(("o_proj.weight", "down_proj.weight"))
                std = INIT_STD / math.sqrt(2 * self.cfg.layers) if adds else INIT_STD
                nn.init.normal_(p, std=std)

    def new_cache(self) -> list[LayerCache]:
        return [LayerCache() for _ in self.model.layers]

    def forward(self, ids: torch.Tensor, cache: list[LayerCache] | None = None) -> torch.Tensor:
        # the output table is the input table, shared
        return F.linear(self.model(ids, cache), self.model.embed_tokens.weight)


@torch.no_grad()
def greedy(model: Qwen3, ids: list[int], limit: int, stop: int | None = None) -> list[int]:
    """Up to `limit` most likely next tokens, ending before `stop`. Simple and slow: every step
    reads the whole text again."""
    device = model.model.embed_tokens.weight.device
    out: list[int] = []
    while len(out) < limit:
        token = int(model(torch.tensor([ids + out], device=device))[0, -1].argmax())
        if token == stop:
            break
        out.append(token)
    return out


@torch.no_grad()
def greedy_cached(
    model: Qwen3, ids: list[int], limit: int, stops: Collection[int] = ()
) -> list[int]:
    """As `greedy`, reading each token once: for long prompts. Ends before a stop token, or when
    the context is full."""
    device = model.model.embed_tokens.weight.device
    cache, out, read = model.new_cache(), [], ids
    while len(out) < limit:
        # only the last position's scores are needed; a long prompt's would take gigabytes
        hidden = model.model(torch.tensor([read], device=device), cache)[:, -1]
        token = int(F.linear(hidden, model.model.embed_tokens.weight).argmax())
        if token in stops:
            break
        out.append(token)
        if len(ids) + len(out) > model.cfg.context:
            break
        read = [token]
    return out
