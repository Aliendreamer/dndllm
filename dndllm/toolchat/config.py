"""The tool-chat config (`configs/toolchat/questions.yaml`); every error names the bad field."""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from dndllm.config_util import (
    ConfigError,
    check_keys,
    fraction,
    load_yaml,
    seed,
    share,
    text_field,
    whole,
)
from dndllm.toolchat.extra import ExtraConfig, load_extra


@dataclass(frozen=True)
class ToolchatConfig:
    folder: Path  # questions/, raw/, reports/ and conversations.parquet
    pairs: Path
    app_documents: Path  # only these are asked about
    other_documents: tuple[Path, ...]  # names a made-up one may not have
    tokenizer_dir: Path
    context: int
    seed: int
    batches: int
    batch_size: int
    held_out_share: float
    made_up_share: float
    pairs_seed: int
    pairs_holdout: float
    name_2014_share: float
    edition_wordings: tuple[str, ...]
    expected_tools: tuple[str, ...]
    wordings: dict[str, tuple[str, ...]]  # kind of fact → ways to ask for it
    made_up: dict[str, tuple[str, ...]]  # kind of fact → names that do not exist
    not_found: tuple[str, ...]
    extra: tuple[ExtraConfig, ...] = ()  # further sets of questions, in order

    @property
    def questions_dir(self) -> Path:
        return self.folder / "questions"

    @property
    def raw_dir(self) -> Path:
        return self.folder / "raw"

    @property
    def reports_dir(self) -> Path:
        return self.folder / "reports"

    @property
    def conversations(self) -> Path:
        return self.folder / "conversations.parquet"


def _texts(value: Any, name: str, holds: tuple[str, ...] = ()) -> tuple[str, ...]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(v, str) and v.strip() for v in value)
    ):
        raise ConfigError(f"{name} must be a list of texts, got {value!r}")
    for text in value:
        if missing := [h for h in holds if h not in text]:
            raise ConfigError(f"{name}: {text!r} lacks {', '.join(missing)}")
    return tuple(value)


def _kinds(raw: dict, name: str, holds: tuple[str, ...] = ()) -> dict[str, tuple[str, ...]]:
    value = raw.get(name)
    if not isinstance(value, dict) or not value:
        raise ConfigError(f"{name} must map kinds of facts to lists, got {value!r}")
    return {str(k): _texts(v, f"{name}.{k}", holds) for k, v in value.items()}


def load_config(path: Path | str) -> ToolchatConfig:
    raw = load_yaml(path)
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: expected a mapping")
    extra = raw.pop("extra", [])
    check_keys(raw, {f.name for f in fields(ToolchatConfig)} - {"extra"}, str(path))
    wordings = _kinds(raw, "wordings", ("{name}",))
    made_up = _kinds(raw, "made_up")
    if unknown := sorted(set(made_up) - set(wordings)):
        raise ConfigError(f"made_up: no wordings for {', '.join(unknown)}")
    files = _texts([extra] if isinstance(extra, str) else extra, "extra") if extra else ()
    extra = tuple(load_extra(Path(file), _texts, _kinds) for file in files)
    for some in extra:
        if unknown := sorted(some.made_up_fields - set(wordings)):
            raise ConfigError(f"extra made_up: no wordings for {', '.join(unknown)}")
    folders = ("folder", "pairs", "app_documents", "tokenizer_dir")
    return ToolchatConfig(
        **{name: Path(text_field(raw, name, "config")) for name in folders},
        other_documents=tuple(map(Path, _texts(raw.get("other_documents"), "other_documents"))),
        **{name: whole(raw, name, 1) for name in ("context", "batches", "batch_size")},
        seed=seed(raw),
        pairs_seed=whole(raw, "pairs_seed", 0),
        **{name: fraction(raw, name) for name in ("held_out_share", "made_up_share")},
        pairs_holdout=fraction(raw, "pairs_holdout"),
        name_2014_share=share(raw, "name_2014_share", zero=True),
        edition_wordings=_texts(
            raw.get("edition_wordings"), "edition_wordings", ("{question}", "{edition}")
        ),
        expected_tools=_texts(raw.get("expected_tools"), "expected_tools"),
        wordings=wordings,
        made_up=made_up,
        not_found=_texts(raw.get("not_found"), "not_found"),
        extra=extra,
    )
