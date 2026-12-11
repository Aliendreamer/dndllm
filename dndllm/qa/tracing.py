"""What a Q&A run asked and got, sent to the MLflow server of the config (spec: Model calls are
traced).

The model is called over plain HTTP, which MLflow can't trace by itself, so the spans are made
here by hand. Without MLflow settings every function does nothing, and MLflow is never imported.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from dndllm.mlflow_util import use_server
from dndllm.qa.config import QAConfig

_mlflow: Any = None  # the mlflow module when tracing is on


class _NoSpan:
    """Stands in for a span when tracing is off."""

    def set_inputs(self, value: Any) -> None: ...

    def set_outputs(self, value: Any) -> None: ...

    def set_attributes(self, value: dict) -> None: ...


def set_up(cfg: QAConfig) -> None:
    """Turn tracing on or off as the config says."""
    global _mlflow
    _mlflow = None
    if cfg.mlflow_tracking_uri is None or cfg.mlflow_experiment_id is None:
        return
    use_server(cfg.mlflow_tracking_uri)
    os.environ["MLFLOW_EXPERIMENT_ID"] = cfg.mlflow_experiment_id
    import mlflow
    from mlflow.entities.trace_location import MlflowExperimentLocation

    mlflow.tracing.set_destination(MlflowExperimentLocation(cfg.mlflow_experiment_id))
    _mlflow = mlflow


@contextmanager
def span(
    name: str, kind: str, inputs: Any, attributes: dict | None = None, *, when: bool = True
) -> Iterator[Any]:
    """One step of the run, under the step it is in; `kind` is an MLflow span type."""
    if _mlflow is None or not when:
        yield _NoSpan()
        return
    with _mlflow.start_span(name, span_type=kind, attributes=attributes) as live:
        live.set_inputs(inputs)
        yield live


def update_trace(**fields: Any) -> None:
    """Set the current trace's previews or metadata."""
    if _mlflow is not None:
        _mlflow.update_current_trace(**fields)
