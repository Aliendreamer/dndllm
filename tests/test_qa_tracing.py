"""Tracing of the Q&A runs (spec: Model calls are traced), against a fake MLflow."""

import os
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from dndllm.qa import tracing
from dndllm.qa.build import build_pairs
from dndllm.qa.client import ModelError
from dndllm.qa.config import load_config
from tests.qa_fixtures import write_setup
from tests.test_qa_build import FakeClient


class FakeMlflow:
    """Records the spans and trace updates that would be sent."""

    def __init__(self):
        self.spans, self.updates, self._open = [], [], []

    @contextmanager
    def start_span(self, name, span_type, attributes):
        span = SimpleNamespace(name=name, parent=self._open[-1] if self._open else None)
        span.set_inputs = lambda value: setattr(span, "inputs", value)
        span.set_outputs = lambda value: setattr(span, "outputs", value)
        span.attributes = dict(attributes or {})
        span.set_attributes = span.attributes.update
        self.spans.append(span)
        self._open.append(name)
        try:
            yield span
        finally:
            self._open.pop()

    def update_current_trace(self, **kw):
        self.updates.append(kw)


@pytest.fixture
def mlflow(monkeypatch):
    fake = FakeMlflow()
    monkeypatch.setattr(tracing, "_mlflow", fake)
    return fake


@pytest.fixture
def cfg(tmp_path):
    return load_config(write_setup(tmp_path))


def test_one_trace_per_asked_document(cfg, mlflow):
    result = build_pairs(cfg, FakeClient())
    roots = [s for s in mlflow.spans if s.parent is None]
    checks = [s for s in mlflow.spans if s.name == "check_reply"]
    assert len(roots) == len(checks) == 10
    assert {s.name for s in roots} == {"document_pairs"}
    assert {s.parent for s in checks} == {"document_pairs"}
    goat = next(s for s in roots if s.inputs["doc_id"] == "xphb.goat")
    assert "Cave Goat" in goat.inputs["document"]
    assert sum(len(s.outputs["pairs"]) for s in roots) == len(result.pairs)
    assert mlflow.updates[0]["metadata"]["model"] == "fake-model"
    assert "unsupported fact" in mlflow.updates[1]["response_preview"]


def test_stored_replies_are_not_traced(cfg, mlflow):
    build_pairs(cfg, FakeClient())
    mlflow.spans.clear()
    build_pairs(cfg, FakeClient())
    assert mlflow.spans == []


def test_tracing_does_not_change_the_pairs(cfg, mlflow, monkeypatch, tmp_path_factory):
    traced = build_pairs(cfg, FakeClient()).pairs
    monkeypatch.setattr(tracing, "_mlflow", None)
    other = load_config(write_setup(tmp_path_factory.mktemp("untraced")))
    assert build_pairs(other, FakeClient()).pairs == traced


def test_a_model_error_still_stops_the_run(cfg, mlflow):
    with pytest.raises(ModelError):
        build_pairs(cfg, FakeClient(fail_after=0))


def test_set_up_without_settings_turns_tracing_off(cfg, mlflow):
    tracing.set_up(cfg)
    build_pairs(cfg, FakeClient())
    assert mlflow.spans == []


def test_the_config_wins_over_the_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "_mlflow", None)
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "https://elsewhere.example")
    monkeypatch.setenv("MLFLOW_EXPERIMENT_ID", "9")
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "3")
    monkeypatch.setenv("MLFLOW_DISABLE_TELEMETRY", "false")
    settings = {"mlflow_tracking_uri": "http://127.0.0.1:9", "mlflow_experiment_id": "1"}
    experiments = []
    monkeypatch.setattr(
        "mlflow.tracing.set_destination", lambda place: experiments.append(place.experiment_id)
    )
    tracing.set_up(load_config(write_setup(tmp_path, **settings)))
    assert os.environ["MLFLOW_TRACKING_URI"] == "http://127.0.0.1:9"
    assert os.environ["MLFLOW_EXPERIMENT_ID"] == "1"
    assert os.environ["MLFLOW_DISABLE_TELEMETRY"] == "true"  # no usage reports to mlflow.org
    assert tracing._mlflow is not None
    assert experiments == ["1"]  # mlflow-tracing can't read the experiment from the environment
