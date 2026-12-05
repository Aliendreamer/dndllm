"""The Phase 0 trial run: train TinyLM on the bundled text and check the loss goes down."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace

import torch

from dndllm.trial_run.model import PRESETS, TinyLM, TrialRunConfig, lm_loss
from dndllm.trial_run.text import CharVocab, load_text

PASS_RATIO = 0.7  # final val loss must be at most 70% of the initial loss
WARMUP_FRACTION = 0.1
THROUGHPUT_SKIP_STEPS = 20  # ignore compile warm-up when measuring tokens/s
EVAL_BATCHES = 8


class NoGpuError(RuntimeError):
    """The trial run was asked to use CUDA but no GPU is visible."""


@dataclass
class TrialRunResult:
    device: str
    preset: str
    steps: int
    seed: int
    lr: float
    bf16: bool
    compiled: bool
    # Always True: the model always calls scaled_dot_product_attention (reported per spec).
    # Which kernel SDPA picks (Flash or not) is verified by `dndllm gpu-check`, not here.
    sdpa: bool
    initial_loss: float
    final_loss: float
    passed: bool
    tokens_per_sec: float
    peak_vram_gb: float
    wall_seconds: float
    params: int
    torch_version: str
    cuda_build: str | None


def _lr_at(step: int, total: int, peak: float) -> float:
    """Linear warmup, then cosine decay down to 10% of the peak."""
    warmup = max(1, int(total * WARMUP_FRACTION))
    if step < warmup:
        return peak * (step + 1) / warmup
    progress = (step - warmup) / max(1, total - warmup)
    return peak * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * progress)))


def _batch(data: torch.Tensor, cfg: TrialRunConfig, gen: torch.Generator):
    """Random windows of `context` tokens; one gather on data's device, no Python loop."""
    starts = torch.randint(0, len(data) - cfg.context - 1, (cfg.batch_size,), generator=gen)
    idx = starts.to(data.device)[:, None] + torch.arange(cfg.context, device=data.device)
    return data[idx], data[idx + 1]


@torch.no_grad()
def _eval_loss(model, data, cfg, autocast) -> float:
    model.eval()
    gen = torch.Generator().manual_seed(1234)  # same eval batches every time
    losses = []
    for _ in range(EVAL_BATCHES):
        x, y = _batch(data, cfg, gen)
        with autocast():
            losses.append(lm_loss(model(x), y).item())
    model.train()
    return sum(losses) / len(losses)


def run_trial(
    device: str = "cuda",
    steps: int | None = None,
    use_compile: bool | None = None,
    seed: int = 0,
    lr: float | None = None,
) -> TrialRunResult:
    on_gpu = device == "cuda"
    if on_gpu and not torch.cuda.is_available():
        raise NoGpuError("CUDA not available")
    preset = "gpu" if on_gpu else "cpu"
    cfg = PRESETS[preset]
    cfg = replace(
        cfg,
        steps=cfg.steps if steps is None else steps,
        lr=cfg.lr if lr is None else lr,
    )
    use_compile = on_gpu if use_compile is None else use_compile
    use_bf16 = on_gpu

    text = load_text()
    vocab = CharVocab.from_text(text)
    data = vocab.encode(text).to(device)  # ~0.3M tokens: keep the whole corpus on the device
    split = int(len(data) * 0.9)
    train_data, val_data = data[:split], data[split:]

    torch.manual_seed(seed)
    model = TinyLM(vocab.size, cfg).to(device)
    params = sum(p.numel() for p in model.parameters())
    forward_model = torch.compile(model) if use_compile else model
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=0.1)

    def autocast():
        return torch.autocast(device_type=device, dtype=torch.bfloat16, enabled=use_bf16)

    def sync():
        if on_gpu:
            torch.cuda.synchronize()

    if on_gpu:
        torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    initial = _eval_loss(model, val_data, cfg, autocast)

    gen = torch.Generator().manual_seed(seed)
    skip = min(THROUGHPUT_SKIP_STEPS, cfg.steps - 1)
    timed_start = started
    for step in range(cfg.steps):
        if step == skip:
            sync()
            timed_start = time.perf_counter()
        for group in optimizer.param_groups:
            group["lr"] = _lr_at(step, cfg.steps, cfg.lr)
        x, y = _batch(train_data, cfg, gen)
        with autocast():
            loss = lm_loss(forward_model(x), y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
    sync()
    timed_tokens = (cfg.steps - max(skip, 0)) * cfg.batch_size * cfg.context
    tokens_per_sec = timed_tokens / max(time.perf_counter() - timed_start, 1e-9)

    final = _eval_loss(model, val_data, cfg, autocast)
    return TrialRunResult(
        device=device,
        preset=preset,
        steps=cfg.steps,
        seed=seed,
        lr=cfg.lr,
        bf16=use_bf16,
        compiled=use_compile,
        sdpa=True,
        initial_loss=initial,
        final_loss=final,
        passed=final <= PASS_RATIO * initial,
        tokens_per_sec=tokens_per_sec,
        peak_vram_gb=torch.cuda.max_memory_allocated() / 1024**3 if on_gpu else 0.0,
        wall_seconds=time.perf_counter() - started,
        params=params,
        torch_version=torch.__version__,
        cuda_build=torch.version.cuda,
    )


def format_report(r: TrialRunResult) -> str:
    def on_off(flag: bool) -> str:
        return "on" if flag else "off"

    return "\n".join(
        [
            f"dndllm trial-run ({r.device}, preset {r.preset}, "
            f"{r.params / 1e6:.1f}M params, seed {r.seed})",
            f"  bf16 {on_off(r.bf16)} | sdpa {on_off(r.sdpa)} | compile {on_off(r.compiled)}",
            f"  steps {r.steps} | lr {r.lr:g}",
            f"  loss: initial {r.initial_loss:.3f} -> final {r.final_loss:.3f} "
            f"({r.final_loss / r.initial_loss:.0%} of initial, pass needs <= {PASS_RATIO:.0%})",
            f"  tokens/s {r.tokens_per_sec:,.0f} | peak VRAM {r.peak_vram_gb:.2f} GB "
            f"| wall {r.wall_seconds:.1f}s",
            f"  {'PASS' if r.passed else 'FAIL'}",
        ]
    )
