"""What the model writes when it continues a few fixed prompts (spec: Sample text)."""

from __future__ import annotations

from collections.abc import Callable

import torch
from tokenizers import Tokenizer

from dndllm.tokenizer.train import EOT

TEMPERATURE = 0.8
LIKELIEST = 50  # tokens to draw from
SEED = 0


@torch.no_grad()
def continue_text(
    model: Callable[[torch.Tensor], torch.Tensor],
    tok: Tokenizer,
    prompt: str,
    tokens: int,
    context: int,
    device: str,
) -> str:
    """Up to `tokens` more tokens. The draw is made on the CPU with a seed of its own: it repeats
    exactly, and leaves training's random numbers alone (design D4)."""
    draw = torch.Generator().manual_seed(SEED)
    ids = tok.encode(prompt).ids
    start, end = len(ids), tok.token_to_id(EOT)
    for _ in range(tokens):
        scores = model(torch.tensor([ids[-context:]], device=device))[0, -1].float().cpu()
        best = scores.topk(min(LIKELIEST, len(scores)))
        chances = torch.softmax(best.values / TEMPERATURE, dim=-1)
        token = int(best.indices[torch.multinomial(chances, 1, generator=draw)])
        if token == end:
            break
        ids.append(token)
    return tok.decode(ids[start:])
