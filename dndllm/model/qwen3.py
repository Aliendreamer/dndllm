"""Our model: a GPT-style decoder in the Qwen3 layout.

Each layer lets every token look back at the tokens before it (attention), then processes each
token on its own (feed-forward). Parameter names are Hugging Face's Qwen3 names, so the tests
can compare with the reference and the export can use the standard name map.
"""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import nn

from dndllm.model.config import NORM_EPS, ROPE_THETA, ModelConfig

INIT_STD = 0.02


def rotary_table(cfg: ModelConfig) -> tuple[torch.Tensor, torch.Tensor]:
    """(cos, sin) of every position's rotation angles, each (context, head width)."""
    half = torch.arange(0, cfg.head_width, 2).float() / cfg.head_width
    angles = torch.outer(torch.arange(cfg.context).float(), ROPE_THETA**-half)
    angles = torch.cat((angles, angles), dim=-1)
    return angles.cos(), angles.sin()


def rotate(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """Turn each query or key by its position's angles: how the model knows word order."""
    a, b = x.chunk(2, dim=-1)
    return x * cos + torch.cat((-b, a), dim=-1) * sin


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

    def forward(self, x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
        batch, length, width = x.shape
        heads = (batch, length, -1, self.head_width)
        q = self.q_norm(self.q_proj(x).view(heads)).transpose(1, 2)
        k = self.k_norm(self.k_proj(x).view(heads)).transpose(1, 2)
        v = self.v_proj(x).view(heads).transpose(1, 2)
        q, k = rotate(q, cos, sin).to(v.dtype), rotate(k, cos, sin).to(v.dtype)
        out = F.scaled_dot_product_attention(q, k, v, is_causal=True)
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

    def forward(self, x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
        x = x + self.self_attn(self.input_layernorm(x), cos, sin)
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

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        length = ids.shape[1]
        if length > self.context:
            raise ValueError(f"the input has {length} tokens, the context holds {self.context}")
        x = self.embed_tokens(ids)
        for layer in self.layers:
            x = layer(x, self.cos[:length], self.sin[:length])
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

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        # the output table is the input table, shared
        return F.linear(self.model(ids), self.model.embed_tokens.weight)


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
