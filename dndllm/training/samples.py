"""What the model writes when it continues a few fixed prompts (spec: Sample text), and how it
answers questions (instruction-tuning: Answer samples)."""

from __future__ import annotations

from collections.abc import Callable

import torch
from tokenizers import Tokenizer

from dndllm.tokenizer.train import EOT

IM_END = "<|im_end|>"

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


def answer_precision(device: str) -> torch.autocast:
    """How the model runs to answer and to train: bfloat16 on the GPU, float32 on the CPU."""
    return torch.autocast(device, dtype=torch.bfloat16, enabled=device == "cuda")


def end_ids(tok: Tokenizer) -> set[int]:
    """The markers an answer ends at: end of turn, end of text."""
    return {tok.token_to_id(IM_END), tok.token_to_id(EOT)}


@torch.no_grad()
def answer(
    model: Callable[[torch.Tensor], torch.Tensor],
    tok: Tokenizer,
    prompt: str,
    tokens: int,
    context: int,
    device: str,
) -> str:
    """The model's answer to a chat prompt: always its likeliest next token, up to `tokens`, ending
    at the end-of-turn or end-of-text marker (instruction-tuning design D8)."""
    ids = tok.encode(prompt, add_special_tokens=False).ids
    start, ends = len(ids), end_ids(tok)
    for _ in range(tokens):
        token = int(model(torch.tensor([ids[-context:]], device=device))[0, -1].argmax())
        if token in ends:
            break
        ids.append(token)
    return tok.decode(ids[start:])
