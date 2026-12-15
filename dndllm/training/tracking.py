"""Copies the run log to MLflow while training goes on (spec: Run shown in MLflow).

A background thread reads new lines of `metrics.jsonl` and sends them. Whatever goes wrong here
stays here: training neither waits nor stops, and the next turn tries again (design D1–D3).
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dndllm.io import write_json
from dndllm.mlflow_util import use_server
from dndllm.training.config import TrainConfig

EVERY = 10.0  # seconds between turns
LAST_WAIT = 30.0  # seconds the end of a session may wait for the last turn
BATCH = 900  # numbers per request; MLflow takes at most 1,000

# the log's name of a number → its MLflow name; charts are grouped by the part before the slash
NAMES = {
    "loss": "train/loss",
    "lr": "train/learning_rate",
    "grad_norm": "train/grad_norm",
    "tokens_per_s": "speed/tokens_per_second",
    "gpu_gb": "speed/gpu_gb",
    "hours_left": "speed/hours_left",
}
KINDS = ("train", "val", "long", "toolchat", "sample")  # the log lines that are sent
SMOOTH = 100  # steps in the smoothed training loss (stage2 design D2)
READABLE_FROM = 500  # the readable copies leave out the steep first steps
LATE = f"readable/from_step_{READABLE_FROM}/"


def connect(uri: str) -> Any:
    use_server(uri)
    from mlflow import MlflowClient

    return MlflowClient(uri)


def send_scores(
    uri: str,
    experiment: str,
    run_name: str,
    *,
    params: dict[str, object],
    scores: dict[str, float],
    report: Path,
    say: Callable[[str], None],
) -> None:
    """One finished MLflow run with a scored checkpoint's numbers and its report file. MLflow down:
    one warning, for the report file has it all."""
    try:
        from mlflow.entities import Metric, Param

        client = connect(uri)
        found = client.get_experiment_by_name(experiment)
        experiment_id = found.experiment_id if found else client.create_experiment(experiment)
        run_id = client.create_run(experiment_id, run_name=run_name).info.run_id
        now = round(time.time() * 1000)
        client.log_batch(
            run_id,
            metrics=[Metric(k, v, now, 0) for k, v in scores.items()],
            params=[Param(k, str(v)) for k, v in params.items()],
        )
        client.log_text(run_id, report.read_text(), "report.json")
        client.set_terminated(run_id, "FINISHED")
        say(f"MLflow: run {run_name} in {experiment}")
    except Exception as exc:  # noqa: BLE001 - MLflow trouble never loses the score
        say(
            f"MLflow could not be reached ({type(exc).__name__}: {exc}); the report file has it all"
        )


def _numbers(row: dict, smoothed: float | None = None) -> dict[str, float]:
    """A row's MLflow numbers; `smoothed`: a train row's average loss over the last steps."""
    late = row["step"] >= READABLE_FROM
    if row["kind"] == "val":
        numbers = {f"held_out/{source}": loss for source, loss in row["losses"].items()}
        return numbers | ({LATE + k: v for k, v in numbers.items()} if late else {})
    if row["kind"] in ("long", "toolchat"):  # checks with scores of their own (B6, D8)
        return {f"{row['kind']}/{name}": value for name, value in row["scores"].items()}
    if row["kind"] == "train":
        numbers = {name: row[key] for key, name in NAMES.items()}
        if smoothed is None:
            return numbers
        numbers["readable/loss_avg100"] = smoothed
        if late:
            numbers |= {LATE + "loss": row["loss"], LATE + "loss_avg100": smoothed}
        return numbers
    return {}


def _sample_text(sample: dict) -> str:
    """The prompt and what the model wrote; a held-out pair's answer also has the expected one."""
    expected = f"\n(expected: {sample['expected']})" if "expected" in sample else ""
    return f"[{sample['prompt']}]{sample['text']}{expected}"


def _params(cfg: TrainConfig) -> dict[str, str]:
    values = cfg.result_fields()
    model = values.pop("model")
    values |= {f"model.{k}": v for k, v in model.items()}
    values |= {f"general.{source}": share for source, share in values.pop("general")}
    values["game"] = ", ".join(values["game"])
    return {k: str(v) for k, v in values.items()}


class Tracker:
    """Sends what MLflow lacks of one run's log. Not for use by two threads at once."""

    def __init__(self, cfg: TrainConfig, fresh: bool, say: Callable[[str], None]) -> None:
        """`fresh`: the run starts from step 0, so it gets a new MLflow run."""
        self.cfg, self.say = cfg, say
        self._log = cfg.run_dir / "metrics.jsonl"
        self._state_file = cfg.run_dir / "mlflow.json"
        self._read = 0  # bytes of the log already handled
        self._client: Any = None
        self._failing = False
        self._recent: deque[float] = deque(maxlen=SMOOTH)  # the last train losses read
        self._smoothed: dict[int, float] = {}  # step -> smoothed loss, of this turn's rows
        self._place = {"uri": cfg.mlflow_tracking_uri, "experiment": cfg.mlflow_experiment}
        if fresh:  # now, not when MLflow answers: the next session must not join the old run
            self._state_file.unlink(missing_ok=True)
        self._state = self._load_state()

    def _load_state(self) -> dict:
        """The MLflow run so far: its id, its status, and the last step sent of each kind."""
        try:
            state = json.loads(self._state_file.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return state if state.get("place") == self._place else {}

    def turn(self, status: str | None = None) -> bool:
        """Send what is new, and the run's status if it changed; False when that failed."""
        try:
            self._send(status)
        except Exception as exc:  # noqa: BLE001 - nothing here may stop training
            if not self._failing:
                reason = (str(exc).splitlines() or [""])[0][:200] or type(exc).__name__
                self.say(f"  MLflow: {reason} (training goes on; will try again)")
            self._failing = True
            return False
        if self._failing:
            self.say("  MLflow is back and has the missing numbers")
        self._failing = False
        return True

    def _send(self, status: str | None) -> None:
        rows, end = self._new_rows()
        recent = deque(self._recent, maxlen=SMOOTH)  # kept only if this turn succeeds
        smoothed = {}
        for row in rows:  # every row read, sent or not, so a restart gives the same averages
            if row["kind"] == "train":
                recent.append(row["loss"])
                smoothed[row["step"]] = sum(recent) / len(recent)
        self._smoothed = smoothed
        sent = self._state.get("sent", {})
        rows = [r for r in rows if r["kind"] in KINDS and r["step"] > sent.get(r["kind"], -1)]
        if rows or (status and self._state.get("status") != status):
            if self._client is None:
                self._client = connect(self.cfg.mlflow_tracking_uri)
            if "run_id" not in self._state:
                self._start_run()
            self._send_rows(rows)
            if status and self._state["status"] != status:
                self._set_status(status)
        self._read, self._recent = end, recent

    def _new_rows(self) -> tuple[list[dict], int]:
        """The log's unread whole lines, and where they end."""
        with self._log.open("rb") as file:
            file.seek(self._read)
            data = file.read()
        data = data[: data.rfind(b"\n") + 1]  # the last line may still be being written
        return [json.loads(line) for line in data.splitlines()], self._read + len(data)

    def _start_run(self) -> None:
        from mlflow.entities import Param

        client, name = self._client, self.cfg.mlflow_experiment
        found = client.get_experiment_by_name(name)
        experiment = found.experiment_id if found else client.create_experiment(name)
        run_id = client.create_run(experiment, run_name=self.cfg.run_dir.name).info.run_id
        client.log_batch(run_id, params=[Param(k, v) for k, v in _params(self.cfg).items()])
        self._state = {"place": self._place, "run_id": run_id, "status": "RUNNING", "sent": {}}
        self._save_state()

    def _send_rows(self, rows: list[dict]) -> None:
        from mlflow.entities import Metric

        metrics: list = []
        reached: dict[str, int] = {}

        def flush() -> None:
            if metrics:
                self._client.log_batch(self._state["run_id"], metrics=list(metrics))
            if reached:
                self._state["sent"].update(reached)
                self._save_state()
            metrics.clear()
            reached.clear()

        for row in rows:
            numbers = _numbers(row, self._smoothed.get(row["step"]))
            if len(metrics) + len(numbers) > BATCH:
                flush()
            when = round(row["time"] * 1000)
            metrics += [Metric(k, v, when, row["step"]) for k, v in numbers.items()]
            if row["kind"] == "sample":
                text = "\n\n".join(_sample_text(s) for s in row["samples"])
                file = f"samples/step-{row['step']:09}.txt"
                self._client.log_text(self._state["run_id"], text + "\n", file)
            reached[row["kind"]] = row["step"]
        flush()

    def _set_status(self, status: str) -> None:
        if status == "RUNNING":
            self._client.update_run(self._state["run_id"], status=status)
        else:
            self._client.set_terminated(self._state["run_id"], status=status)
        self._state["status"] = status
        self._save_state()

    def _save_state(self) -> None:
        write_json(self._state_file, self._state)


@contextmanager
def followed(
    cfg: TrainConfig, fresh: bool, say: Callable[[str], None]
) -> Iterator[Callable[[str], None]]:
    """Send the run log to MLflow for as long as the block runs. The block gets a function to
    name the status the run ends with; without it, the run failed."""
    if cfg.mlflow_tracking_uri is None:
        yield lambda status: None
        return
    tracker = Tracker(cfg, fresh, say)
    over, status, complete = threading.Event(), ["FAILED"], []

    def work() -> None:
        tracker.turn("RUNNING")
        while not over.wait(EVERY):
            tracker.turn("RUNNING")
        complete.append(tracker.turn(status[0]))

    thread = threading.Thread(target=work, name="mlflow", daemon=True)
    thread.start()
    try:
        yield lambda end: status.__setitem__(0, end)
    finally:
        over.set()
        thread.join(LAST_WAIT)
        if complete != [True]:
            say("  MLflow lacks the last numbers; the same command sends them")


def catch_up(cfg: TrainConfig, say: Callable[[str], None]) -> None:
    """Send what MLflow lacks of a finished run."""
    if cfg.mlflow_tracking_uri is not None:
        Tracker(cfg, fresh=False, say=say).turn("FINISHED")
