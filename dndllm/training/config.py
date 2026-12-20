"""A training config file (`configs/train/*.yaml`) loaded into a frozen dataclass."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from dndllm.config_util import (
    SHARE_TOLERANCE,
    ConfigError,
    check_keys,
    fraction,
    load_yaml,
    share,
    text_field,
    whole,
)
from dndllm.mlflow_util import mlflow_settings
from dndllm.model.config import ModelConfig
from dndllm.model.config import load_config as load_model_config


class TrainingError(RuntimeError):
    """Training cannot start or go on; the message says why."""


@dataclass(frozen=True)
class TrainConfig:
    model: ModelConfig
    run_dir: Path
    tokens_dir: Path
    tokenizer_dir: Path
    seed: int
    total_tokens: int
    batch_size: int  # windows on the GPU at once
    accumulate: int  # batches per step
    lr: float
    warmup_steps: int
    general: dict[str, float]  # source → its share of the general text
    game: tuple[str, ...]
    game_share: float
    checkpoint_minutes: int
    milestone_steps: int
    eval_steps: int
    eval_windows: int
    sample_prompts: tuple[str, ...] = ()  # continued by the model at every validation
    sample_tokens: int = 60
    mlflow_tracking_uri: str | None = None  # the local MLflow server; None: nothing is sent
    mlflow_experiment: str | None = None
    init_from: Path | None = None  # a checkpoint whose model weights a new run starts from
    # Q&A pairs (stage 3; instruction-tuning design D6): the pairs file, its share of the windows,
    # the share of its documents held out, and the questions answered at every validation
    pairs: Path | None = None
    pairs_share: float = 0.0
    pairs_holdout: float = 0.02
    sample_questions: tuple[tuple[str, str, str], ...] = ()  # (system, edition, question)
    answer_tokens: int = 40
    # Tool conversations (tool-calls design D7): the file, and its share of the windows
    toolchat: Path | None = None
    toolchat_share: float = 0.0
    # kind of question → how often a pass reads each of its conversations (tool-choice design C8)
    toolchat_repeat: dict[str, int] = field(default_factory=dict)

    @property
    def step_windows(self) -> int:
        return self.batch_size * self.accumulate

    @property
    def step_tokens(self) -> int:
        return self.step_windows * self.model.context

    @property
    def total_steps(self) -> int:
        return self.total_tokens // self.step_tokens

    @property
    def sources(self) -> tuple[str, ...]:
        return (*self.general, *self.game)

    @property
    def masked(self) -> bool:
        """Whether some windows hold conversations, of which only a part counts in the loss."""
        return self.pairs is not None or self.toolchat is not None

    def english(self, losses: dict[str, Any]) -> Any:
        """General English: the general sources' scores weighed by their shares."""
        return sum(part * losses[source] for source, part in self.general.items())

    def result_fields(self) -> dict[str, Any]:
        """What decides the trained weights: not where files are, how often to save, or
        what to show."""
        values = asdict(self)
        # init_from, pairs and toolchat: their files' hashes are used instead
        for name in FOLDERS + INTERVALS + SHOWN + ("init_from", "pairs", "toolchat"):
            del values[name]
        if self.toolchat is None:
            del values["toolchat_share"]
        if not self.toolchat_repeat:
            del values["toolchat_repeat"]
        if self.pairs is None:  # a run without pairs keeps the identity it had before them
            for name in PAIRS_FIELDS:
                values.pop(name, None)  # the shown ones are gone already
        return {**values, "general": list(self.general.items()), "game": list(self.game)}


FOLDERS = ("run_dir", "tokens_dir", "tokenizer_dir")
INTERVALS = ("checkpoint_minutes", "milestone_steps", "eval_steps", "eval_windows")
SHOWN = (
    "sample_prompts",
    "sample_tokens",
    "mlflow_tracking_uri",
    "mlflow_experiment",
    "sample_questions",
    "answer_tokens",
)
PAIRS_FIELDS = ("pairs_share", "pairs_holdout", "sample_questions", "answer_tokens")
QUESTION_KEYS = ("system", "edition", "question")


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _model(raw: dict) -> ModelConfig:
    path = text_field(raw, "model", "config")
    try:
        return load_model_config(path)
    except FileNotFoundError as exc:
        raise ConfigError(f"model: no file {path}") from exc


def _general(value: Any) -> dict[str, float]:
    if (
        not isinstance(value, dict)
        or not all(_number(part) and part > 0 for part in value.values())
        or abs(sum(value.values()) - 1) > SHARE_TOLERANCE
    ):
        raise ConfigError(f"general must map sources to shares that add up to 1, got {value!r}")
    return {str(source): float(part) for source, part in value.items()}


def _game(value: Any, general: dict[str, float]) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"game must be a list of sources, got {value!r}")
    if len(set(value)) < len(value) or set(value) & set(general):
        raise ConfigError("game names a source twice, or one that general has too")
    return tuple(value)


def _prompts(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"sample_prompts must be a list of texts, got {value!r}")
    return tuple(value)


def _questions(value: Any) -> tuple[tuple[str, str, str], ...]:
    def valid(q: Any) -> bool:
        return (
            isinstance(q, dict)
            and set(q) == set(QUESTION_KEYS)
            and all(isinstance(q[k], str) for k in QUESTION_KEYS)
            and bool(q["system"].strip() and q["question"].strip())
        )

    if not isinstance(value, list) or not all(valid(q) for q in value):
        raise ConfigError(
            "sample_questions must be a list of {system, edition, question} "
            f"(edition may be empty), got {value!r}"
        )
    return tuple(tuple(q[k].strip() for k in QUESTION_KEYS) for q in value)


def _toolchat(raw: dict) -> dict[str, Any]:
    """The tool conversations settings; none of them without a conversations file."""
    if "toolchat" not in raw:
        if given := [name for name in ("toolchat_share", "toolchat_repeat") if name in raw]:
            raise ConfigError(f"{', '.join(given)} needs a conversations file (toolchat: …)")
        return {}
    repeat = raw.get("toolchat_repeat", {})
    if not isinstance(repeat, dict):
        raise ConfigError(f"toolchat_repeat must map kinds to whole numbers, got {repeat!r}")
    return {
        "toolchat": Path(text_field(raw, "toolchat", "config")),
        "toolchat_share": share(raw, "toolchat_share"),
        "toolchat_repeat": {
            kind: whole({f"toolchat_repeat.{kind}": times}, f"toolchat_repeat.{kind}", 1)
            for kind, times in repeat.items()
        },
    }


def _pairs(raw: dict) -> dict[str, Any]:
    """The pairs settings; none of them without a pairs file."""
    if "pairs" not in raw:
        given = [name for name in PAIRS_FIELDS if name in raw]
        if given:
            raise ConfigError(f"{', '.join(given)} need a pairs file (pairs: …)")
        return {}
    defaults = {
        "pairs_holdout": TrainConfig.pairs_holdout,
        "answer_tokens": TrainConfig.answer_tokens,
        **raw,
    }
    return {
        "pairs": Path(text_field(raw, "pairs", "config")),
        "pairs_share": share(raw, "pairs_share"),
        "pairs_holdout": fraction(defaults, "pairs_holdout"),
        "sample_questions": _questions(raw.get("sample_questions", [])),
        "answer_tokens": whole(defaults, "answer_tokens", 1),
    }


def parse_config(raw: Any) -> TrainConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, {f.name for f in fields(TrainConfig)}, "config")
    lr, game_share = raw.get("lr"), raw.get("game_share")
    if not _number(lr) or lr <= 0:
        raise ConfigError(f"lr must be a number over 0 (write 0.0006, not 6e-4), got {lr!r}")
    if not _number(game_share) or not 0 <= game_share <= 1:
        raise ConfigError(f"game_share must be a number from 0 to 1, got {game_share!r}")
    general = _general(raw.get("general"))
    counts = ("total_tokens", "batch_size", "accumulate", *INTERVALS)
    mlflow_uri, mlflow_experiment = mlflow_settings(raw, "mlflow_experiment")
    cfg = TrainConfig(
        model=_model(raw),
        **{name: Path(text_field(raw, name, "config")) for name in FOLDERS},
        seed=whole(raw, "seed", 0),
        lr=float(lr),
        warmup_steps=whole(raw, "warmup_steps", 0),
        general=general,
        game=_game(raw.get("game"), general),
        game_share=float(game_share),
        **{name: whole(raw, name, 1) for name in counts},
        sample_prompts=_prompts(raw.get("sample_prompts", [])),
        sample_tokens=whole({"sample_tokens": 60, **raw}, "sample_tokens", 1),
        mlflow_tracking_uri=mlflow_uri,
        mlflow_experiment=mlflow_experiment,
        init_from=Path(text_field(raw, "init_from", "config")) if "init_from" in raw else None,
        **_pairs(raw),
        **_toolchat(raw),
    )
    if cfg.pairs_share + cfg.toolchat_share > 1 + SHARE_TOLERANCE:
        raise ConfigError(
            f"pairs_share {cfg.pairs_share} and toolchat_share {cfg.toolchat_share} "
            "add up to more than 1"
        )
    if cfg.total_steps < 1:
        raise ConfigError(f"total_tokens must be at least one step's {cfg.step_tokens:,} tokens")
    if cfg.warmup_steps >= cfg.total_steps:
        raise ConfigError(f"warmup_steps must be fewer than the run's {cfg.total_steps:,} steps")
    return cfg


def load_config(path: Path | str) -> TrainConfig:
    return parse_config(load_yaml(path))
