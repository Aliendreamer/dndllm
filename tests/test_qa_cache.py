from dndllm.qa.cache import ReplyCache, reply_key


def _entry(doc_id, text="{}"):
    return {"doc_id": doc_id, "reply": text, "output_tokens": 5, "seconds": 1.0, "gen_seconds": 0.5}


def test_replies_survive_a_new_run(tmp_path):
    path = tmp_path / "cache" / "replies.jsonl"
    cache = ReplyCache(path)
    cache.put("k1", _entry("a"))
    cache.put("k2", _entry("b"))
    again = ReplyCache(path)
    assert again.get("k1")["doc_id"] == "a" and again.get("k2")["doc_id"] == "b"
    assert again.get("missing") is None


def test_a_damaged_last_line_is_skipped(tmp_path):
    path = tmp_path / "replies.jsonl"
    ReplyCache(path).put("k1", _entry("a"))
    with path.open("a") as f:
        f.write('{"key": "k2", "doc_id": "b", "rep')  # a run stopped mid-write
    cache = ReplyCache(path)
    assert cache.get("k1") and cache.get("k2") is None
    cache.put("k3", _entry("c"))
    reread = ReplyCache(path)
    assert reread.get("k1") and reread.get("k3")["doc_id"] == "c"


def test_key_changes_with_prompt_model_count_and_text():
    base = reply_key(1, "m", "opts", 3, "text")
    assert base == reply_key(1, "m", "opts", 3, "text")
    assert (
        len(
            {
                base,
                reply_key(2, "m", "opts", 3, "text"),
                reply_key(1, "n", "opts", 3, "text"),
                reply_key(1, "m", "opts", 4, "text"),
                reply_key(1, "m", "opts", 3, "text!"),
                reply_key(1, "m", "other options", 3, "text"),
            }
        )
        == 6
    )
