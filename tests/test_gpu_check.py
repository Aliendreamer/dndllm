import io
import json

import pytest
import torch

from dndllm.cli import main
from dndllm.env import gpu_check
from dndllm.env.gpu_check import CheckResult, Probe


def _ok(name):
    return Probe(name, lambda: CheckResult(name, True, "fine"), needs_cuda=False)


def _boom(name, hint=""):
    def probe():
        raise RuntimeError("kaboom")

    return Probe(name, probe, hint, needs_cuda=False)


def test_cuda_probes_are_skipped_without_gpu(monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    called = []
    gpu_probe = Probe("gpu_only", lambda: called.append(1) or CheckResult("gpu_only", True, ""))
    (result,) = gpu_check.run_probes([gpu_probe])
    assert not called
    assert not result.ok
    assert "skipped" in result.detail
    assert result.hint == gpu_check.NEEDS_GPU_HINT


def test_failing_probe_gets_its_own_hint():
    (result,) = gpu_check.run_probes([_boom("thing", hint="try turning it off and on")])
    assert result.hint == "try turning it off and on"


def test_report_without_cuda_has_versions_and_no_device(monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    report = gpu_check.environment_report()
    assert report["torch_version"] == torch.__version__
    assert report["cuda_available"] is False
    assert report["gpu_name"] is None


def test_no_cuda_fails_with_hint_and_no_traceback(monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    out = io.StringIO()
    code = gpu_check.run(out=out)
    text = out.getvalue()
    assert code != 0
    assert "FAIL" in text
    assert "sandbox" in text
    assert "Traceback" not in text
    assert "build-essential" not in text  # downstream probes point at the cuda check instead


def test_half_broken_driver_report_does_not_crash(monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)

    def broken(*_):
        raise RuntimeError("CUDA driver error: unknown error")

    monkeypatch.setattr(torch.cuda, "get_device_properties", broken)
    report = gpu_check.environment_report()
    assert "CUDA driver error" in report["error"]
    out = io.StringIO()
    code = gpu_check.run(probes=[_ok("a")], out=out)
    assert code != 0  # a report error alone is a failure
    assert "CUDA driver error" in out.getvalue()
    assert "Traceback" not in out.getvalue()


def test_driver_cuda_version_reads_libcuda(monkeypatch):
    class FakeLibCuda:
        def cuDriverGetVersion(self, out):  # noqa: N802 (CUDA driver API name)
            out._obj.value = 13000
            return 0

    monkeypatch.setattr(gpu_check.ctypes, "CDLL", lambda name: FakeLibCuda())
    assert gpu_check._driver_cuda_version() == "13.0"


def test_driver_cuda_version_is_none_without_libcuda(monkeypatch):
    def missing(name):
        raise OSError("libcuda.so.1: cannot open shared object file")

    monkeypatch.setattr(gpu_check.ctypes, "CDLL", missing)
    assert gpu_check._driver_cuda_version() is None


def test_failing_probe_does_not_stop_the_others():
    probes = [_ok("first"), _boom("second"), _ok("third")]
    results = gpu_check.run_probes(probes)
    assert [r.name for r in results] == ["first", "second", "third"]
    assert [r.ok for r in results] == [True, False, True]
    assert "kaboom" in results[1].detail


def test_exit_code_reflects_failures():
    assert gpu_check.run(probes=[_ok("a"), _ok("b")], out=io.StringIO()) == 0
    assert gpu_check.run(probes=[_ok("a"), _boom("b")], out=io.StringIO()) != 0


def test_human_output_lists_every_check():
    out = io.StringIO()
    gpu_check.run(probes=[_ok("alpha"), _boom("beta")], out=out)
    text = out.getvalue()
    assert "PASS" in text and "alpha" in text
    assert "FAIL" in text and "beta" in text


def test_json_output_is_a_single_object():
    out = io.StringIO()
    code = gpu_check.run(probes=[_ok("alpha"), _boom("beta")], json_output=True, out=out)
    data = json.loads(out.getvalue())
    assert code != 0
    assert data["ok"] is False
    assert "torch_version" in data["report"]
    assert {c["name"]: c["ok"] for c in data["checks"]} == {"alpha": True, "beta": False}


def test_cli_gpu_check_json_without_cuda(monkeypatch, capsys):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    code = main(["gpu-check", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code != 0
    assert data["checks"][0]["name"] == "cuda"
    assert data["checks"][0]["ok"] is False


@pytest.mark.gpu
def test_all_checks_pass_on_real_gpu():
    results = gpu_check.run_probes(gpu_check.default_probes())
    failed = [(r.name, r.detail) for r in results if not r.ok]
    assert not failed
