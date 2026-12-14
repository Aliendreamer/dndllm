"""The quiz config (`configs/quiz.yaml`); every error names the bad field."""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

from dndllm.config_util import ConfigError, check_keys, load_yaml, seed, text_field, whole
from dndllm.mlflow_util import mlflow_settings

SPOT_KEYS = ("system", "edition", "question")


@dataclass(frozen=True)
class QuizConfig:
    qa_dir: Path
    cases_dir: Path
    case_sets: tuple[str, ...]
    books_2024: tuple[str, ...]
    answer_tokens: int
    case_answer_tokens: int
    seed: int
    spot_checks: tuple[tuple[str, str, str], ...]
    mlflow_tracking_uri: str | None
    mlflow_experiment: str | None


def _names(raw: dict, key: str, required: bool) -> tuple[str, ...]:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{key} must be a list of names, got {value!r}")
    if required and not value:
        raise ConfigError(f"{key} must name at least one")
    return tuple(value)


def _spot_checks(raw: dict) -> tuple[tuple[str, str, str], ...]:
    value = raw.get("spot_checks", [])
    ok = isinstance(value, list) and all(
        isinstance(v, dict)
        and set(v) == set(SPOT_KEYS)
        and all(isinstance(v[k], str) for k in SPOT_KEYS)
        and v["system"]
        and v["question"]
        for v in value
    )
    if not ok:
        raise ConfigError(f"spot_checks must be a list of {{{', '.join(SPOT_KEYS)}}}")
    return tuple((v["system"], v["edition"], v["question"]) for v in value)


def load_config(path: Path | str) -> QuizConfig:
    raw = load_yaml(path)
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: expected a mapping")
    check_keys(raw, {f.name for f in fields(QuizConfig)}, str(path))
    uri, experiment = mlflow_settings(raw, "mlflow_experiment")
    return QuizConfig(
        qa_dir=Path(text_field(raw, "qa_dir", "config")),
        cases_dir=Path(text_field(raw, "cases_dir", "config")),
        case_sets=_names(raw, "case_sets", required=True),
        books_2024=_names(raw, "books_2024", required=False),
        answer_tokens=whole(raw, "answer_tokens", 1),
        case_answer_tokens=whole(raw, "case_answer_tokens", 1),
        seed=seed(raw),
        spot_checks=_spot_checks(raw),
        mlflow_tracking_uri=uri,
        mlflow_experiment=experiment,
    )
