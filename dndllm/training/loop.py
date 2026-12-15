"""Train the model, or continue a stopped run."""

from __future__ import annotations

import fcntl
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

from dndllm.io import file_hash
from dndllm.model.qwen3 import Qwen3
from dndllm.tokenizer.train import TOKENIZER_FILE, fingerprint, load_tokenizer
from dndllm.toolchat.check import AT_VALIDATION, check, model_reply, sample, shown
from dndllm.training import long
from dndllm.training.checkpoints import check_identity, latest, load, model_weights, save
from dndllm.training.config import TrainConfig, TrainingError
from dndllm.training.data import BLOCK, open_mix, spread, token_files, val_windows
from dndllm.training.metrics import MetricLog
from dndllm.training.pairs import ID_BITS, NOT_COUNTED, Pairs, open_pairs, prompt_text, system_line
from dndllm.training.samples import answer, answer_precision, continue_text
from dndllm.training.toolchat import ToolChats, open_toolchat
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
    """Everything that decides the trained weights (design D2); the starting checkpoint and the
    pairs file by their content, so moving a file is fine and replacing it is not (stage2 design
    D1, instruction-tuning D6)."""
    hashed = {
        "starting checkpoint": ("init_from", cfg.init_from),
        "pairs file": ("pairs", cfg.pairs),
        "toolchat file": ("toolchat", cfg.toolchat),
    }
    return {
        **cfg.result_fields(),
        "tokenizer": fingerprint(cfg.tokenizer_dir / TOKENIZER_FILE),
        **{f"tokens of {source}": files for source, files in token_files(cfg).items()},
        **{key: _file_hash(path, field) for key, (field, path) in hashed.items() if path},
    }


def _file_hash(path: Path, field: str) -> str:
    try:
        return file_hash(path)
    except OSError as exc:
        raise TrainingError(f"{field} {path} cannot be read ({exc.strerror})") from exc


def _start_from(run: _Run, path: Path, say: Callable[[str], None]) -> None:
    """Take the model weights of another run's checkpoint; refuse another model shape or
    tokenizer. Another context length or rotary base is fine (long-context design D3)."""
    weights, old = model_weights(path, run.identity, "init_from", shape_only=True)
    run.trainer.model.load_state_dict(weights)
    say(f"starting from the weights of {path}")
    new = run.trainer.model.cfg
    if (old["context"], old["rope_theta"]) != (new.context, new.rope_theta):
        say(
            f"  context {old['context']:,} → {new.context:,}, "
            f"rotary base {old['rope_theta']:,.0f} → {new.rope_theta:,.0f}"
        )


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


IGNORE = -100  # a target that does not count in the loss
HELD_SAMPLES = 4  # held-out pairs answered at every validation


def token_losses(logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    """The loss of every target, shaped as the targets; 0 where not counted."""
    return F.cross_entropy(
        logits.flatten(0, 1), targets.flatten(), ignore_index=IGNORE, reduction="none"
    ).view(targets.shape)


def window_losses(logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    """Each window's average loss over its counted targets (instruction-tuning design D4)."""
    per_token = token_losses(logits, targets)
    counted = (targets != IGNORE).sum(1)  # ignored targets already have a loss of 0
    return per_token.sum(1) / counted.clamp(min=1)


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
        # With pairs, every window weighs the same and only counted tokens count in it; without,
        # the loss is the plain mean, as before pairs existed (instruction-tuning design D4).
        self.masked = cfg.masked
        self._loss = self._window_loss_sum if self.masked else self._mean_loss
        # validation uses the plain one: its odd batch sizes would each be compiled again
        self._train_loss = torch.compile(self._loss) if use_compile else self._loss
        # what one micro-batch's loss is divided by, so the step's loss is its average
        self._per_step = cfg.step_windows if self.masked else cfg.accumulate

    def _mean_loss(self, x: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        return F.cross_entropy(self.model(x).flatten(0, 1), y.flatten())

    def _window_loss_sum(self, x: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        return window_losses(self.model(x), y).sum()

    def _autocast(self) -> torch.autocast:
        return answer_precision(self.device)

    def _batches(self, windows: np.ndarray) -> Iterator[tuple[torch.Tensor, torch.Tensor]]:
        """(read, predict) pairs of at most `batch_size` windows: the answers are one ahead. A
        token marked as not counted is read, but is not an answer to score (`IGNORE`)."""
        for part in torch.from_numpy(windows.astype(np.int64)).split(self.cfg.batch_size):
            part = part.to(self.device)
            if not self.masked:
                yield part[:, :-1], part[:, 1:]
                continue
            ids, counted = part & ID_BITS, (part & NOT_COUNTED) == 0
            yield ids[:, :-1], torch.where(counted[:, 1:], ids[:, 1:], IGNORE)

    def step(self, windows: np.ndarray, lr: float) -> tuple[float, float]:
        """One update; returns the loss and gradient size, or raises before a bad update."""
        for group in self.optimizer.param_groups:
            group["lr"] = lr
        self.optimizer.zero_grad(set_to_none=True)
        total = torch.zeros((), device=self.device)
        for x, y in self._batches(windows):
            with self._autocast():
                loss = self._train_loss(x, y) / self._per_step
            loss.backward()
            total += loss.detach()
        norm = torch.nn.utils.clip_grad_norm_(self.model.parameters(), CLIP)
        loss, norm = total.item(), norm.item()
        if not math.isfinite(loss) or not math.isfinite(norm):
            raise TrainingError(f"the loss or gradient is not a number (loss {loss}, {norm=})")
        self.optimizer.step()
        return loss, norm

    @torch.no_grad()
    def position_losses(self, windows: np.ndarray) -> torch.Tensor:
        """The loss at each position of text windows, averaged over them; its mean is `score`."""
        total = torch.zeros(windows.shape[1] - 1, device=self.device)
        for x, y in self._batches(windows):
            with self._autocast():
                total += token_losses(self.model(x), y).sum(0)
        return total.cpu() / len(windows)

    @torch.no_grad()
    def score(self, windows: np.ndarray) -> float:
        total = 0.0
        for x, y in self._batches(windows):
            with self._autocast():
                loss = self._loss(x, y).item()
            total += loss if self.masked else loss * len(x)  # masked: already a sum over windows
        return total / len(windows)

    def continued(self, tok: Tokenizer, prompt: str) -> str:
        """The prompt's continuation, as the model would write it now."""
        cfg = self.cfg
        with self._autocast():
            return continue_text(
                self.model, tok, prompt, cfg.sample_tokens, cfg.model.context, self.device
            )

    def answered(self, tok: Tokenizer, prompt: str) -> str:
        """The answer to a chat prompt, as the model would give it now."""
        cfg = self.cfg
        with self._autocast():
            return answer(
                self.model, tok, prompt, cfg.answer_tokens, cfg.model.context, self.device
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
        self.pairs: Pairs | None = open_pairs(cfg, tok) if cfg.pairs else None
        self.toolchat: ToolChats | None = None
        if cfg.toolchat:
            held = {row["doc_id"] for row in self.pairs.held_rows} if self.pairs else None
            self.toolchat = open_toolchat(cfg, tok, held)
        self.mix = open_mix(
            cfg,
            self.pairs.train.windows if self.pairs else None,
            self.toolchat.train.windows if self.toolchat else None,
        )
        self.val = val_windows(cfg)
        if self.pairs:
            self.val["pairs"] = spread(self.pairs.held.windows, cfg.eval_windows)
        if self.toolchat:
            self.val["toolchat"] = spread(self.toolchat.held.windows, cfg.eval_windows)
        self.long = long.LongChecks(cfg, tok) if long.wanted(cfg) else None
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
        # a long run's general English is scored by position, for its quarters (one pass)
        by_position = {
            source: self.trainer.position_losses(self.val[source])
            for source in (self.cfg.general if self.long and not self.trainer.masked else ())
        }
        losses = {
            source: float(by_position[source].mean())
            if source in by_position
            else self.trainer.score(w)
            for source, w in self.val.items()
        }
        english = self.cfg.english(losses)
        log.write("val", self.step, losses={"english": english, **losses})
        game = " | ".join(f"{source} {losses[source]:.3f}" for source in self.cfg.game)
        self.say(f"  held-out text: English {english:.3f} | {game}")
        if "pairs" in losses:
            self.say(f"  held-out pairs: {losses['pairs']:.3f}")
        if self.toolchat:
            self.say(f"  tool conversations, held-out loss: {losses['toolchat']:.3f}")
            reply = model_reply(self.trainer.model, self.tok, self.trainer.device)
            checked = check(reply, self.tok, sample(self.toolchat.held_rows, AT_VALIDATION))
            log.write("toolchat", self.step, scores=checked.scores, conversations=checked.rows)
            self.say(shown(checked))
        if self.long:
            scores = self.long.run(self.trainer, by_position)
            windows = {source: len(w) for source, w in self.val.items()}
            log.write("long", self.step, scores=scores, windows=windows)
            for line in long.shown(scores, windows, self.cfg):
                self.say(line)
        samples = [
            {"prompt": prompt, "text": self.trainer.continued(self.tok, prompt)}
            for prompt in self.cfg.sample_prompts
        ] + self._answers()
        if samples:
            log.write("sample", self.step, samples=samples)

    def _answers(self) -> list[dict]:
        """The configured questions and the first held-out pairs, answered (design D8)."""
        asked = [(s, e, q, None) for s, e, q in self.cfg.sample_questions]
        if self.pairs:
            asked += [
                (r["system"], r["edition"], r["question"], r["answer"])
                for r in self.pairs.held_rows[:HELD_SAMPLES]
            ]
        out = []
        for system, edition, question, expected in asked:
            text = self.trainer.answered(self.tok, prompt_text(system, edition, question))
            sample = {"prompt": f"{system_line(system, edition)}: {question}", "text": f" → {text}"}
            out.append(sample | ({"expected": expected} if expected is not None else {}))
            hint = f" (expected: {expected})" if expected is not None else ""
            self.say(f"  [{sample['prompt']}]{sample['text']}{hint}")
        return out

    def _passes(self, stream: str, windows: int) -> float:
        """How often the run reads each of a stream's windows."""
        per_block = next(s.per_block for s in self.mix.streams if s.name == stream)
        return self.cfg.total_steps * self.cfg.step_windows * per_block / BLOCK / windows

    def report_toolchat(self) -> None:
        chats = self.toolchat
        if not chats:
            return
        windows = len(chats.train.windows)
        self.say(
            f"tool conversations: {chats.train_count:,} to train on in {windows:,} windows, "
            f"about {self._passes('toolchat', windows):.1f} passes over them; "
            f"{len(chats.held_rows):,} held out; "
            f"{chats.train.too_long + chats.held.too_long:,} too long, left out"
        )

    def report_pairs(self) -> None:
        """What a run with pairs trains on and holds out (spec: Packed conversations)."""
        pairs = self.pairs
        if not pairs:
            return
        windows = len(pairs.train.windows)
        passes = self._passes("pairs", windows)
        held_docs = len({row["doc_id"] for row in pairs.held_rows})
        too_long = pairs.train.too_long + pairs.held.too_long
        none = [system for system, n in pairs.held_by_system.items() if not n]
        held = ", ".join(f"{system} {n:,}" for system, n in sorted(pairs.held_by_system.items()))
        self.say(
            f"pairs: {pairs.train_pairs:,} to train on in {windows:,} windows, "
            f"about {passes:.1f} passes over them; {len(pairs.held_rows):,} held out "
            f"({held_docs:,} documents: {held}); {pairs.twins:,} left out as twins of held-out "
            f"pairs; {too_long:,} too long, left out"
        )
        if none:
            self.say(f"  no held-out pairs for {', '.join(none)}: no score for it")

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
        run.report_pairs()
        run.report_toolchat()
        if saved:
            check_identity(saved["identity"], run.identity)
            run.restore(saved)
            if run.step >= cfg.total_steps:
                say(f"{cfg.run_dir} is already finished ({run.step:,} steps)")
                catch_up(cfg, say)
                return {"step": run.step, "finished": True}
            say(f"continuing from step {run.step:,}")
        elif cfg.init_from:
            _start_from(run, cfg.init_from, say)
        del saved  # 1.5 GB
        with closing(MetricLog(cfg.run_dir / "metrics.jsonl", run.step or None)) as log:
            log.write("start", run.step, device=device, torch=torch.__version__)
            with followed(cfg, run.step == 0, say) as ends_as:
                run.go(log, min(cfg.total_steps, stop_at or cfg.total_steps), stop)
                ends_as("FINISHED" if run.step >= cfg.total_steps else "KILLED")
    return {"step": run.step, "finished": run.step >= cfg.total_steps}
