"""The report lines every document build shares."""

from dndllm.report import missing_lines, summary_lines


def test_summary_counts_documents_tokens_and_sets():
    sets = ("train", "train", "quiz", "val")
    docs = [{"est_tokens": 500, "holdout": s} for s in sets]
    assert summary_lines("dnd", docs, "data/dnd") == [
        "dndllm dnd build → data/dnd (token counts are estimates: characters / 4)",
        "  documents 4, 2.00k tokens: train 2, quiz 1 (trained on, no Q&A), val 1 (held out)",
    ]


def test_summary_of_no_documents():
    assert "documents 0" in summary_lines("dnd", [], "out")[1]


def test_missing_line_only_when_something_is_missing():
    assert missing_lines([], "sections", "books") == []
    assert missing_lines(["a", "b"], "sections", "books") == [
        "  missing: 2 sections in holdout.json are no longer in the books "
        "(their assignments are kept)"
    ]
