"""Shared pytest setup: skip GPU-marked tests when no CUDA GPU is visible."""

import pytest
import torch


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if torch.cuda.is_available():
        return
    skip_gpu = pytest.mark.skip(
        reason="no CUDA GPU visible (driver missing, GPU busy elsewhere, or sandbox hides it)"
    )
    for item in items:
        if "gpu" in item.keywords:
            item.add_marker(skip_gpu)
