"""The toolchat commands and the recording script's refusals."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

from dndllm.cli import main
from dndllm.toolchat.config import load_config
from tests.toolchat_fixtures import write_world

ROOT = Path(__file__).resolve().parents[1]


def test_questions_then_build_without_a_recording(tmp_path, capsys):
    config = str(write_world(tmp_path))
    assert main(["toolchat", "questions", "--config", config]) == 0
    assert "40 questions in 4 batches" in capsys.readouterr().out
    assert main(["toolchat", "build", "--config", config]) == 1
    assert "record a batch first" in capsys.readouterr().out


@pytest.mark.parametrize(
    "listen,to",
    [("nowhere", "http://x:1"), ("127.0.0.1:0", "x:1"), ("203.0.113.1:1", "http://x:1")],
)
def test_a_relay_that_cannot_start_says_so(tmp_path, capsys, listen, to):
    args = ["toolchat", "relay", "--listen", listen, "--to", to, "--out", str(tmp_path)]
    assert main(args) == 1
    assert "FAIL" in capsys.readouterr().out


def _record(tmp_path, *args, **env):
    return subprocess.run(
        ["bash", str(ROOT / "scripts/toolchat-record.sh"), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "TOOLCHAT_DIR": str(tmp_path / "toolchat"), **env},
    )


def test_the_script_refuses_without_questions(tmp_path):
    result = _record(tmp_path)
    assert result.returncode == 1 and "toolchat questions" in result.stderr


def test_the_script_refuses_without_a_relay_naming_its_address(tmp_path):
    main(["toolchat", "questions", "--config", str(write_world(tmp_path))])
    result = _record(tmp_path, TOOLCHAT_RELAY="http://127.0.0.1:9")
    assert result.returncode == 1 and "http://127.0.0.1:9" in result.stderr


def test_the_script_and_the_app_use_the_relays_port():
    override = yaml.safe_load((ROOT / "configs/toolchat/app-override.yml").read_text())
    (setting,) = override["services"]["app"]["environment"]
    script = (ROOT / "scripts/toolchat-record.sh").read_text()
    assert setting.endswith(":11435") and "172.17.0.1:11435" in script


@pytest.mark.parametrize("name", ["toolchat", "tool-choice"])
def test_the_training_configs_hold_out_what_the_questions_do(name):
    train = yaml.safe_load((ROOT / f"configs/train/{name}.yaml").read_text())
    asked = load_config(ROOT / "configs/toolchat/questions.yaml")
    assert (train["seed"], train["pairs_holdout"]) == (asked.pairs_seed, asked.pairs_holdout)


# --- the whole script, with stand-ins for docker, dotnet and curl ---

FAKE_DOCKER = r"""#!/usr/bin/env bash
# container paths live under $FAKE; the eval "run" writes a report and, as the relay would, a line
echo "$*" >> "$FAKE/calls"
verb=$1; shift
if [ "$verb" = cp ]; then
  [ "$1" = -q ] && shift
  from=${1/#app:/$FAKE}; to=${2/#app:/$FAKE}
  cp -r "$from" "$to"; exit
fi
while [[ $1 == -* ]]; do shift 2; done
shift   # the container's name
case "$1 ${2:-}" in
  "printenv "*) echo "${FAKE_BASE:-http://dndllm-relay:11435}" ;;
  "mkdir -p") mkdir -p "$FAKE$3" ;;
  "rm -rf") rm -rf "$FAKE$3" ;;
  "sh -c")
    if [[ "$*" == *ModelEval.dll* ]]; then
      [ -n "${FAKE_SILENT:-}" ] || echo '{}' >> "$TOOLCHAT_DIR/raw/day.jsonl"
      dir="$FAKE${@: -1}"; mkdir -p "$dir"
      echo "{\"cases\": [], \"infraErrors\": ${FAKE_INFRA:-0}}" > "$dir/x-full.json"
      exit 2
    elif [[ "$3" == ls* ]]; then
      ls -1 "$FAKE$(sed 's/ls -1 \([^ ]*\) .*/\1/' <<< "$3")" | tail -1
    fi ;;
esac
"""


@pytest.fixture
def fakes(tmp_path):
    """Questions on disk and the stand-ins on PATH; returns the script's environment."""
    main(["toolchat", "questions", "--config", str(write_world(tmp_path))])
    data = tmp_path / "toolchat"
    (data / "raw").mkdir()
    tools = tmp_path / "bin"
    tools.mkdir()
    scripts = {
        "docker": FAKE_DOCKER,
        "dotnet": '#!/usr/bin/env bash\nwhile [ "$1" != -o ]; do shift; done; mkdir -p "$2"\n',
        "curl": '#!/usr/bin/env bash\n[[ "$*" != *__relay* ]] || echo "$FAKE_FOLDER"\n',
    }
    for name, text in scripts.items():
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    (tmp_path / "container/tmp").mkdir(parents=True)
    return {
        "PATH": f"{tools}:{os.environ['PATH']}",
        "FAKE": str(tmp_path / "container"),
        "FAKE_FOLDER": str((data / "raw").resolve()),
        "APP_CONTAINER": "app",
    }


def _reports(tmp_path):
    return sorted(f.name for f in (tmp_path / "toolchat/reports").glob("*"))


def test_the_first_batch_records_and_the_next_run_goes_on(tmp_path, fakes):
    first = _record(tmp_path, "1", **fakes)
    assert first.returncode == 0, first.stderr
    assert _reports(tmp_path) == ["batch-001.json"]
    rest = _record(tmp_path, **fakes)
    assert rest.returncode == 0 and "batch-001.json: already recorded" in rest.stdout
    assert _reports(tmp_path) == [f"batch-{i:03}.json" for i in (1, 2, 3, 4)]
    assert not list((tmp_path / "container/tmp").iterdir())  # cleaned up in the container


@pytest.mark.parametrize(
    "fault,says",
    [
        ({"FAKE_INFRA": "6"}, "technical reasons"),
        ({"FAKE_SILENT": "1"}, "recorded nothing"),
    ],
)
def test_a_batch_that_went_wrong_is_not_kept(tmp_path, fakes, fault, says):
    result = _record(tmp_path, "1", **fakes, **fault)
    assert result.returncode == 1 and says in result.stderr
    assert _reports(tmp_path) == []


@pytest.mark.parametrize(
    "fault,says",
    [
        ({"FAKE_BASE": "http://ollama:11434"}, "not to the relay"),
        ({"FAKE_FOLDER": "/elsewhere/raw"}, "/elsewhere/raw"),
    ],
)
def test_a_wrong_set_up_is_found_before_any_question(tmp_path, fakes, fault, says):
    result = _record(tmp_path, "1", **(fakes | fault))
    assert result.returncode == 1 and says in result.stderr
    calls = tmp_path / "container/calls"
    assert not calls.exists() or "ModelEval" not in calls.read_text()


def test_stopping_ends_the_questions_in_the_container_too(tmp_path, fakes):
    _record(tmp_path, "1", **fakes)
    calls = (tmp_path / "container/calls").read_text()
    assert "kill" in calls and "/pid" in calls
