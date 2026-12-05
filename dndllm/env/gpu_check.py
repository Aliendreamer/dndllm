"""Check that this machine can train with our stack: CUDA, bf16, Flash Attention, torch.compile.

Each check is an independent probe; one failing never stops the others.
"""

from __future__ import annotations

import ctypes
import json
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import NamedTuple, TextIO

import torch
import torch.nn.functional as F
from torch import nn

NO_GPU_HINT = (
    "GPU not visible: check the NVIDIA driver (nvidia-smi), or on WSL2 run outside "
    "the Claude sandbox, which can hide /dev/dxg."
)
NEEDS_GPU_HINT = "needs a visible GPU; see the cuda check above"


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str
    hint: str = ""


class Probe(NamedTuple):
    name: str
    fn: Callable[[], CheckResult]
    hint: str = ""  # shown when the probe fails or raises
    needs_cuda: bool = True  # skipped (as FAIL) when no GPU is visible


def _driver_cuda_version() -> str | None:
    """Highest CUDA version the installed driver supports, straight from libcuda."""
    try:
        libcuda = ctypes.CDLL("libcuda.so.1")
        version = ctypes.c_int()
        if libcuda.cuDriverGetVersion(ctypes.byref(version)) != 0:
            return None
    except (OSError, AttributeError):
        return None
    return f"{version.value // 1000}.{(version.value % 1000) // 10}"


def environment_report() -> dict:
    report = {
        "torch_version": torch.__version__,
        "cuda_build": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(),
        "driver_cuda_version": None,
        "gpu_name": None,
        "vram_gb": None,
        "capability": None,
        "arch_list": [],
        "error": None,
    }
    if not report["cuda_available"]:
        return report
    try:  # a half-broken driver is exactly what this tool must survive
        props = torch.cuda.get_device_properties(0)
        return report | {
            "driver_cuda_version": _driver_cuda_version(),
            "gpu_name": props.name,
            "vram_gb": round(props.total_memory / 1024**3, 1),
            "capability": f"{props.major}.{props.minor}",
            "arch_list": torch.cuda.get_arch_list(),
        }
    except Exception as exc:
        return report | {"error": f"{type(exc).__name__}: {exc}".splitlines()[0]}


def check_cuda() -> CheckResult:
    if not torch.cuda.is_available():
        return CheckResult("cuda", False, "torch.cuda.is_available() is False", NO_GPU_HINT)
    major, minor = torch.cuda.get_device_capability(0)
    arch = f"sm_{major}{minor}"
    if arch not in torch.cuda.get_arch_list():
        detail = f"PyTorch build has no {arch} kernels (has {torch.cuda.get_arch_list()})"
        hint = "install a PyTorch build for this GPU (Blackwell needs CUDA 12.8+)"
        return CheckResult("cuda", False, detail, hint)
    return CheckResult("cuda", True, f"{torch.cuda.get_device_name(0)} ({arch})")


def check_bf16_matmul() -> CheckResult:
    a = torch.randn(256, 256, device="cuda")
    b = torch.randn(256, 256, device="cuda")
    exact = a @ b
    approx = (a.bfloat16() @ b.bfloat16()).float()
    rel_err = ((approx - exact).norm() / exact.norm()).item()
    return CheckResult("bf16_matmul", rel_err < 2e-2, f"relative error vs fp32 {rel_err:.2e}")


def check_flash_attention() -> CheckResult:
    from torch.nn.attention import SDPBackend, sdpa_kernel

    q, k, v = (torch.randn(1, 4, 128, 64, device="cuda", dtype=torch.bfloat16) for _ in range(3))
    with sdpa_kernel(SDPBackend.FLASH_ATTENTION):
        flash = F.scaled_dot_product_attention(q, k, v, is_causal=True)
    with sdpa_kernel(SDPBackend.MATH):
        reference = F.scaled_dot_product_attention(q, k, v, is_causal=True)
    max_diff = (flash.float() - reference.float()).abs().max().item()
    detail = f"flash backend ran, max diff vs math {max_diff:.2e}"
    return CheckResult("flash_attention", max_diff < 5e-2, detail)


def check_torch_compile() -> CheckResult:
    model = nn.Sequential(nn.Linear(64, 64), nn.GELU(), nn.Linear(64, 1)).cuda()
    compiled = torch.compile(model)
    x = torch.randn(32, 64, device="cuda")
    out = compiled(x)
    out.sum().backward()
    max_diff = (out - model(x)).abs().max().item()
    detail = f"compiled forward+backward ok, max diff vs eager {max_diff:.2e}"
    return CheckResult("torch_compile", max_diff < 1e-3, detail)


def default_probes() -> list[Probe]:
    return [
        Probe("cuda", check_cuda, NO_GPU_HINT, needs_cuda=False),
        Probe(
            "bf16_matmul",
            check_bf16_matmul,
            "bf16 needs an Ampere-or-newer GPU and a CUDA build of PyTorch.",
        ),
        Probe(
            "flash_attention",
            check_flash_attention,
            "Flash Attention kernel unavailable: the PyTorch build may not support this GPU "
            "(Blackwell needs a CUDA 12.8+ build).",
        ),
        Probe(
            "torch_compile",
            check_torch_compile,
            "torch.compile needs Triton and a C compiler: install build-essential and "
            "python3.12-dev, or train with --no-compile.",
        ),
    ]


def run_probes(probes: list[Probe]) -> list[CheckResult]:
    gpu_visible = torch.cuda.is_available()
    results = []
    for probe in probes:
        if probe.needs_cuda and not gpu_visible:
            results.append(
                CheckResult(probe.name, False, "skipped: CUDA not available", NEEDS_GPU_HINT)
            )
            continue
        try:
            result = probe.fn()
        except Exception as exc:  # a failing probe must never stop the others
            result = CheckResult(probe.name, False, f"{type(exc).__name__}: {exc}".splitlines()[0])
        if not result.ok and not result.hint:
            result.hint = probe.hint
        results.append(result)
    return results


def _print_human(report: dict, results: list[CheckResult], out: TextIO) -> None:
    print("dndllm gpu-check", file=out)
    print(f"  torch        {report['torch_version']} (CUDA build {report['cuda_build']})", file=out)
    print(f"  driver CUDA  {report['driver_cuda_version'] or '-'}", file=out)
    print(f"  GPU          {report['gpu_name'] or '-'}", file=out)
    print(f"  VRAM         {report['vram_gb'] or '-'} GB", file=out)
    print(f"  capability   {report['capability'] or '-'}", file=out)
    if report["error"]:
        print(f"  FAIL  could not read GPU details: {report['error']}", file=out)
    print("", file=out)
    width = max(len(r.name) for r in results)
    for r in results:
        status = "PASS" if r.ok else "FAIL"
        print(f"  {status}  {r.name:<{width}}  {r.detail}", file=out)
        if not r.ok and r.hint:
            print(f"        {'':<{width}}  hint: {r.hint}", file=out)


def run(
    json_output: bool = False, probes: list[Probe] | None = None, out: TextIO | None = None
) -> int:
    out = out or sys.stdout
    report = environment_report()
    results = run_probes(probes if probes is not None else default_probes())
    ok = all(r.ok for r in results) and report["error"] is None
    if json_output:
        payload = {"ok": ok, "report": report, "checks": [asdict(r) for r in results]}
        print(json.dumps(payload), file=out)
    else:
        _print_human(report, results, out)
    return 0 if ok else 1
