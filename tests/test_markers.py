"""The `network` marker: real-network tests are skipped unless explicitly selected."""

from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

CONFTEST = (Path(__file__).parent / "conftest.py").read_text()
NETWORK_TEST = """
import pytest

@pytest.mark.network
def test_needs_network():
    pass
"""


def test_network_tests_are_skipped_by_default(pytester: pytest.Pytester):
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(NETWORK_TEST)
    result = pytester.runpytest("-ra", "-p", "no:cacheprovider")
    result.assert_outcomes(skipped=1)
    result.stdout.fnmatch_lines(["*network*-m network*"])


def test_network_tests_run_when_selected(pytester: pytest.Pytester):
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(NETWORK_TEST)
    result = pytester.runpytest("-m", "network", "-p", "no:cacheprovider")
    result.assert_outcomes(passed=1)
