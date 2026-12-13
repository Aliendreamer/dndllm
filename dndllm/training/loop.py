"""Train the model, or continue a stopped run."""

from __future__ import annotations

import fcntl
import hashlib
import math
import os
import signal
import threading
import time
import warnings
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from tokenizers import Tokenizer

from dndllm.model.qwen3 import Qwen3
from dndllm.tokenizer.train import TOKENIZER_FILE, fingerprint, load_tokenizer
from dndllm.training.checkpoints import check_identity, latest, load, save
from dndllm.training.config import TrainConfig, TrainingError
from dndllm.training.data import open_mix, token_files, val_windows
from dndllm.training.metrics import MetricLog
from dndllm.training.samples import continue_text
from dndllm.training.tracking import catch_up, followed

FINAL_LR = 0.1  # share of the peak learning rate left at the end
WEIGHT_DECAY = 0.1
BETAS = (0.9, 0.95)
CLIP = 1.0  # the largest gradient a step may apply
MINUTE = 60.0
SAY_EVERY = 10  # steps between lines on the screen
TREND_MEMORY = 0.98  # how much of the smoothed loss carries over to the next step
MAX_CLIMB = 1.0  # how far the smoothed loss may climb above its lowest


class Trend:
    """The smoothed loss: rides out single bad steps, but notices a lasting climb."""

    def __init__(self, average: float | None = None, low: float = math.inf) -> None:
        self.average, self.low = average, low

    def add(self, loss: float) -> bool:
        """Take in a step's loss; True when the run has gone bad."""
        if self.average is None:
            self.average = loss
        self.average = TREND_MEMORY * self.average + (1 - TREND_MEMORY) * loss
        self.low = min(self.low, self.average)
        return self.average > self.low + MAX_CLIMB

    def state(self) -> tuple[float | None, float]:
        return self.average, self.low


def learning_rate(step: int, cfg: TrainConfig) -> float:
    """Rises in a line over the warmup, then falls along a cosine."""
    if step < cfg.warmup_steps:
        return cfg.lr * (step + 1) / cfg.warmup_steps
    progress = (step + 1 - cfg.warmup_steps) / (cfg.total_steps - cfg.warmup_steps)
    return cfg.lr * (FINAL_LR + (1 - FINAL_LR) * (1 + math.cos(math.pi * progress)) / 2)


def identity(cfg: TrainConfig) -> dict:
    """Everything that decides the trained weights (design D2); the starting checkpoint by its
    content, so moving the file is fine and replacing it is not (stage2 design D1)."""
    start = {"starting checkpoint": _file_hash(cfg.init_from)} if cfg.init_from else {}
    return {
        **cfg.result_fields(),
        "tokenizer": fingerprint(cfg.tokenizer_dir / TOKENIZER_FILE),
        **{f"tokens of {source}": files for source, files in token_files(cfg).items()},
        **start,
    }


def _file_hash(path: Path) -> str:
    """SHA-256 of a file read in pieces (a checkpoint is 1.5 GB)."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as file:
            while piece := file.read(1 << 24):
                digest.update(piece)
    except OSError as exc:
        raise TrainingError(f"init_from {path} cannot be read ({exc.strerror})") from exc
    return digest.hexdigest()


def _start_from(run: _Run, path: Path) -> None:
    """Take the model weights of another run's checkpoint; refuse another model or tokenizer."""
    saved = load(path)
    theirs, ours = saved.get("identity", {}), run.identity
    differ = [key for key in ("model", "tokenizer") if theirs.get(key) != ours[key]]
    if differ:
        raise TrainingError(f"init_from {path} was trained with another {' and '.join(differ)}")
    run.trainer.model.load_state_dict(saved["model"])


@contextmanager
def _only_one(run_dir: Path) -> Iterator[None]:
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / "lock").open("w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise TrainingError(f"{run_dir} is already running") from exc
        yield


@contextmanager
def _stop_on_signal() -> Iterator[threading.Event]:
    """Set by the first Ctrl-C, kill or closed terminal; a second one ends the program at once."""
    stop = threading.Event()
    before = {}

    def restore() -> None:
        for sig, handler in before.items():
            signal.signal(sig, handler)

    def on_signal(sig: int, frame: object) -> None:
        stop.set()
        restore()

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        before[sig] = signal.signal(sig, on_signal)
    try:
        yield stop
    finally:
        restore()


class Trainer:
    """The model and its optimizer on one device."""

    def __init__(self, cfg: TrainConfig, device: str, use_compile: bool) -> None:
        self.cfg, self.device = cfg, device
        self.on_gpu = device == "cuda"
        # a harmless speed hint about the norms, shown during validation
        warnings.filterwarnings("ignore", message="Mismatch dtype between input and weight")
        torch.manual_seed(cfg.seed)
        torch.set_float32_matmul_precision("high")
        if self.on_gpu:
            # Same numbers every time (design D6): Flash Attention's default is not repeatable.
            # The matrix library reads its setting when the GPU is first used.
            os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
            torch.use_deterministic_algorithms(True)
        self.model = Qwen3(cfg.model).to(device)
        tables = [p for p in self.model.parameters() if p.dim() == 2]
        norms = [p for p in self.model.parameters() if p.dim() < 2]
        self.optimizer = torch.optim.AdamW(
            [{"params": tables, "weight_decay": WEIGHT_DECAY}, {"params": norms}],
            lr=cfg.lr,
            betas=BETAS,
            weight_decay=0.0,
            fused=self.on_gpu,
        )
        # validation uses the plain one: its odd batch sizes would each be compiled again
        self._train_loss = torch.compile(self._loss) if use_compile else self._loss

    def _loss(self, x: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        return F.cross_entropy(self.model(x).flatten(0, 1), y.flatten())

    def _autocast(self) -> torch.autocast:
        return torch.autocast(self.device, dtype=torch.bfloat16, enabled=self.on_gpu)

    def _batches(self, windows: np.ndarray) -> Iterator[tuple[torch.Tensor, torch.Tensor]]:
        """(read, predict) pairs of at most `batch_size` windows: the answers are one ahead."""
        for part in torch.from_numpy(windows.astype(np.int64)).split(self.cfg.batch_size):
            part = part.to(self.device)
            yield part[:, :-1], part[:, 1:]

    def step(self, windows: np.ndarray, lr: float) -> tuple[float, float]:
        """One update; returns the loss and gradient size, or raises before a bad update."""
        for group in self.optimizer.param_groups:
            group["lr"] = lr
        self.optimizer.zero_grad(set_to_none=True)
        total = torch.zeros((), device=self.device)
        for x, y in self._batches(windows):
            with self._autocast():
                loss = self._train_loss(x, y) / self.cfg.accumulate
            loss.backward()
            total += loss.detach()
        norm = torch.nn.utils.clip_grad_norm_(self.model.parameters(), CLIP)
        loss, norm = total.item(), norm.item()
        if not math.isfinite(loss) or not math.isfinite(norm):
            raise TrainingError(f"the loss or gradient is not a number (loss {loss}, {norm=})")
        self.optimizer.step()
        return loss, norm

    @torch.no_grad()
    def score(self, windows: np.ndarray) -> float:
        total = 0.0
        for x, y in self._batches(windows):
            with self._autocast():
                total += self._loss(x, y).item() * len(x)
        return total / len(windows)

    def continued(self, tok: Tokenizer, prompt: str) -> str:
        """The prompt's continuation, as the model would write it now."""
        cfg = self.cfg
        with self._autocast():
            return continue_text(
                self.model, tok, prompt, cfg.sample_tokens, cfg.model.context, self.device
            )

    def gpu_gb(self) -> float:
        return round(torch.cuda.max_memory_reserved() / 1024**3, 2) if self.on_gpu else 0.0


def _time_left(seconds: float) -> str:
    return f"{seconds / 3600:.1f} h left" if seconds >= 3600 else f"{seconds / 60:.0f} min left"


class _Run:
    """One session of a training run, from its last checkpoint on."""

    def __init__(
        self, cfg: TrainConfig, trainer: Trainer, tok: Tokenizer, say: Callable[[str], None]
    ) -> None:
        self.cfg, self.trainer, self.tok, self.say = cfg, trainer, tok, say
        self.mix, self.val = open_mix(cfg), val_windows(cfg)
        self.identity = identity(cfg)
        self.step = self.saved_step = 0
        self.trend = Trend()
        self.times: list[float] = []

    def restore(self, saved: dict) -> None:
        self.trainer.model.load_state_dict(saved["model"])
        self.trainer.optimizer.load_state_dict(saved["optimizer"])
        self.trend = Trend(*saved["trend"])
        self.step = self.saved_step = saved["step"]

    def save(self) -> None:
        state = {
            "step": self.step,
            "identity": self.identity,
            "trend": self.trend.state(),
            "model": self.trainer.model.state_dict(),
            "optimizer": self.trainer.optimizer.state_dict(),
        }
        path = save(self.cfg.run_dir, self.step, state, self.cfg.milestone_steps)
        self.saved_step = self.step
        self.say(f"  checkpoint saved: {path}")

    def validate(self, log: MetricLog) -> None:
        losses = {source: self.trainer.score(w) for source, w in self.val.items()}
        english = sum(share * losses[source] for source, share in self.cfg.general.items())
        log.write("val", self.step, losses={"english": english, **losses})
        game = " | ".join(f"{source} {losses[source]:.3f}" for source in self.cfg.game)
        self.say(f"  held-out text: English {english:.3f} | {game}")
        if self.cfg.sample_prompts:
            samples = [
                {"prompt": prompt, "text": self.trainer.continued(self.tok, prompt)}
                for prompt in self.cfg.sample_prompts
            ]
            log.write("sample", self.step, samples=samples)

    def train_step(self, log: MetricLog) -> None:
        cfg, started = self.cfg, time.perf_counter()
        lr = learning_rate(self.step, cfg)
        windows = self.mix.windows(self.step * cfg.step_windows, cfg.step_windows)
        try:
            loss, norm = self.trainer.step(windows, lr)
        except TrainingError as exc:
            raise TrainingError(f"step {self.step + 1}: {exc}") from exc
        self.step += 1
        if self.trend.add(loss):
            raise TrainingError(
                f"step {self.step}: the loss climbed to {self.trend.average:.2f} "
                f"from a low of {self.trend.low:.2f}"
            )
        seconds = time.perf_counter() - started
        self.times.append(seconds)
        speed = round(cfg.step_tokens / seconds)
        recent = self.times[1:][-50:] or self.times  # the first step includes compiling
        left = (cfg.total_steps - self.step) * sum(recent) / len(recent)
        log.write(
            "train",
            self.step,
            tokens=self.step * cfg.step_tokens,
            loss=loss,
            lr=lr,
            grad_norm=norm,
            tokens_per_s=speed,
            gpu_gb=self.trainer.gpu_gb(),
            hours_left=round(left / 3600, 3),
        )
        if self.step % SAY_EVERY == 0 or len(self.times) == 1:
            self.say(
                f"step {self.step:,} / {cfg.total_steps:,} | loss {loss:.3f} | "
                f"{speed:,} tokens/s | {self.trainer.gpu_gb()} GB GPU | {_time_left(left)}"
            )

    def go(self, log: MetricLog, end: int, stop: threading.Event) -> None:
        cfg, last_save = self.cfg, time.monotonic()
        if self.step == 0:
            self.validate(log)
        while self.step < end and not stop.is_set():
            self.train_step(log)
            if self.step % cfg.eval_steps == 0 or self.step == cfg.total_steps:
                self.validate(log)
            due = time.monotonic() - last_save >= cfg.checkpoint_minutes * MINUTE
            if due or self.step % cfg.milestone_steps == 0:
                self.save()
                last_save = time.monotonic()
        if self.saved_step != self.step:
            self.save()


def train(
    cfg: TrainConfig,
    device: str = "cuda",
    use_compile: bool = False,
    stop_at: int | None = None,
    say: Callable[[str], None] = print,
) -> dict:
    """Train to the end, to step `stop_at`, or to Ctrl-C; returns the step reached and whether
    the run is finished."""
    if not (cfg.tokenizer_dir / TOKENIZER_FILE).is_file():
        raise TrainingError(f"no tokenizer in {cfg.tokenizer_dir}")
    tok = load_tokenizer(cfg.tokenizer_dir)
    vocab = tok.get_vocab_size()
    if vocab != cfg.model.vocab_size:
        raise TrainingError(
            f"the model has {cfg.model.vocab_size:,} words, the tokenizer {vocab:,}"
        )
    if cfg.init_from and not cfg.init_from.is_file():
        raise TrainingError(f"init_from {cfg.init_from} not found")
    with _only_one(cfg.run_dir), _stop_on_signal() as stop:
        path = latest(cfg.run_dir)
        saved = load(path) if path else None
        run = _Run(cfg, Trainer(cfg, device, use_compile), tok, say)
        if saved:
            check_identity(saved["identity"], run.identity)
            run.restore(saved)
            if run.step >= cfg.total_steps:
                say(f"{cfg.run_dir} is already finished ({run.step:,} steps)")
                catch_up(cfg, say)
                return {"step": run.step, "finished": True}
            say(f"continuing from step {run.step:,}")
        elif cfg.init_from:
            _start_from(run, cfg.init_from)
            say(f"starting from the weights of {cfg.init_from}")
        del saved  # 1.5 GB
        with closing(MetricLog(cfg.run_dir / "metrics.jsonl", run.step or None)) as log:
            log.write("start", run.step, device=device, torch=torch.__version__)
            with followed(cfg, run.step == 0, say) as ends_as:
                run.go(log, min(cfg.total_steps, stop_at or cfg.total_steps), stop)
                ends_as("FINISHED" if run.step >= cfg.total_steps else "KILLED")
    return {"step": run.step, "finished": run.step >= cfg.total_steps}
