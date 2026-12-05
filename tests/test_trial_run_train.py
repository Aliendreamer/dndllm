import json

import pytest
import torch

from dndllm.cli import main
from dndllm.trial_run.train import NoGpuError, run_trial


@pytest.fixture(scope="module")
def cpu_result():
    """One full CPU preset run, shared by the tests that only inspect its result."""
    return run_trial(device="cpu", seed=0)


def test_cpu_trial_run_learns_quickly(cpu_result):
    assert cpu_result.passed
    assert cpu_result.final_loss <= 0.7 * cpu_result.initial_loss
    assert cpu_result.wall_seconds < 60
    assert cpu_result.tokens_per_sec > 0


def test_cpu_run_reports_settings(cpu_result):
    assert cpu_result.bf16 is False
    assert cpu_result.compiled is False
    assert cpu_result.sdpa is True


def test_same_seed_same_initial_loss():
    a = run_trial(device="cpu", seed=123, steps=2)
    b = run_trial(device="cpu", seed=123, steps=2)
    c = run_trial(device="cpu", seed=7, steps=2)
    assert a.initial_loss == b.initial_loss
    assert c.initial_loss != a.initial_loss  # the seed really drives the initial weights


def test_unexpected_training_error_is_a_clean_fail(monkeypatch, capsys):
    import dndllm.trial_run.train as train

    def broken(**_):
        raise RuntimeError("Triton not found\nlong internal details")

    monkeypatch.setattr(train, "run_trial", broken)
    code = main(["trial-run", "--device", "cpu"])
    captured = capsys.readouterr()
    assert code == 1
    assert "FAIL" in captured.out
    assert "Triton not found" in captured.out
    assert "gpu-check" in captured.out
    assert "Traceback" not in captured.out + captured.err


def test_steps_must_be_positive(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["trial-run", "--device", "cpu", "--steps", "0"])
    assert exc.value.code == 2
    capsys.readouterr()


def test_run_trial_raises_without_gpu(monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(NoGpuError):
        run_trial(device="cuda")


def test_non_learning_run_fails_via_cli(capsys):
    code = main(["trial-run", "--device", "cpu", "--steps", "20", "--lr", "0"])
    out = capsys.readouterr().out
    assert code != 0
    assert "FAIL" in out
    assert "initial" in out and "final" in out


def test_cli_success_prints_report(capsys):
    code = main(["trial-run", "--device", "cpu", "--seed", "0"])
    out = capsys.readouterr().out
    assert code == 0
    assert "PASS" in out
    for word in ("bf16", "compile", "sdpa", "tokens/s", "wall"):
        assert word in out


def test_cuda_requested_without_gpu_fails_cleanly(monkeypatch, capsys):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    code = main(["trial-run", "--device", "cuda"])
    captured = capsys.readouterr()
    assert code != 0
    assert "--device cpu" in captured.out + captured.err
    assert "Traceback" not in captured.out + captured.err


def test_out_writes_json_summary(tmp_path, capsys):
    out_file = tmp_path / "runs" / "trial-run.json"
    main(["trial-run", "--device", "cpu", "--steps", "5", "--out", str(out_file)])
    capsys.readouterr()
    data = json.loads(out_file.read_text())
    assert data["steps"] == 5
    for key in ("initial_loss", "final_loss", "passed", "tokens_per_sec", "peak_vram_gb",
                "torch_version", "device", "seed", "compiled", "bf16"):
        assert key in data


@pytest.mark.gpu
def test_gpu_trial_run_passes_with_default_settings():
    result = run_trial(device="cuda", seed=0)
    assert result.passed
    assert result.bf16 and result.compiled and result.sdpa
    assert result.peak_vram_gb < 8
    assert result.wall_seconds < 300
