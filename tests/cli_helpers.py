"""Checks shared by the CLI tests."""


def assert_clean_fail(capsys, *words: str) -> None:
    """The command printed a FAIL line naming every word in `words`, and no traceback."""
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "FAIL" in text and "Traceback" not in text
    for word in words:
        assert word in text
