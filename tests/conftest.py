"""Shared pytest setup: skip `network` tests unless selected, and `gpu` tests without a GPU."""

import pytest
import torch


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if "network" not in (config.getoption("-m") or ""):
        skip_network = pytest.mark.skip(reason="real-network test: run with `pytest -m network`")
        for item in items:
            if "network" in item.keywords:
                item.add_marker(skip_network)
    if torch.cuda.is_available():
        return
    skip_gpu = pytest.mark.skip(
        reason="no CUDA GPU visible (driver missing, GPU busy elsewhere, or sandbox hides it)"
    )
    for item in items:
        if "gpu" in item.keywords:
            item.add_marker(skip_gpu)
