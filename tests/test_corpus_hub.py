import time
from pathlib import Path

import pyarrow.parquet as pq
import pytest

import dndllm.corpus.fetch as fetch
from dndllm.corpus.config import load_config
from dndllm.corpus.fetch import HubFetcher

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "corpus.yaml"


@pytest.fixture
def cosmopedia():
    return load_config(CONFIG).sources["cosmopedia"]


def test_download_retries_then_succeeds(monkeypatch, tmp_path, cosmopedia):
    calls = []

    def flaky(repo, path, **kw):
        calls.append(kw)
        if len(calls) < 3:
            raise ConnectionError("network blip")
        return str(tmp_path / path)

    monkeypatch.setattr("huggingface_hub.hf_hub_download", flaky)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    got = HubFetcher(tmp_path).fetch(cosmopedia, "data/khanacademy/train.parquet")
    assert got == tmp_path / "data/khanacademy/train.parquet"
    assert len(calls) == 3
    assert calls[0]["revision"] == cosmopedia.revision
    assert calls[0]["local_dir"] == tmp_path / "cosmopedia"


def test_download_gives_up_after_retries(monkeypatch, tmp_path, cosmopedia):
    def down(repo, path, **kw):
        raise ConnectionError("still down")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", down)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    with pytest.raises(ConnectionError):
        HubFetcher(tmp_path).fetch(cosmopedia, "x.parquet")


def test_prefetched_file_is_not_downloaded_twice(monkeypatch, tmp_path, cosmopedia):
    calls = []
    monkeypatch.setattr(
        "huggingface_hub.hf_hub_download",
        lambda repo, path, **kw: calls.append(path) or str(tmp_path / path),
    )
    fetcher = HubFetcher(tmp_path)
    fetcher.prefetch(cosmopedia, "a.parquet")
    assert fetcher.fetch(cosmopedia, "a.parquet") == tmp_path / "a.parquet"
    assert calls == ["a.parquet"]


def test_list_files_keeps_the_stream_folder_only(monkeypatch, tmp_path, cosmopedia):
    files = ["data/stories/train-0.parquet", "data/stories_extra/x.parquet",
             "data/stories/README.md", "data/stanford/train-0.parquet"]

    class FakeApi:
        def list_repo_files(self, repo, repo_type, revision):
            assert revision == cosmopedia.revision
            return files

    monkeypatch.setattr("huggingface_hub.HfApi", FakeApi)
    got = HubFetcher(tmp_path).list_files(cosmopedia, cosmopedia.streams["stories"])
    assert got == ["data/stories/train-0.parquet"]


@pytest.mark.network
def test_real_download_of_a_small_file(tmp_path, cosmopedia):
    fetcher = HubFetcher(tmp_path)
    files = fetcher.list_files(cosmopedia, cosmopedia.streams["khanacademy"])
    assert files
    local = fetcher.fetch(cosmopedia, files[0])
    assert pq.ParquetFile(local).metadata.num_rows > 0
    assert "text" in pq.ParquetFile(local).schema_arrow.names


def test_permanent_errors_are_not_retried(monkeypatch, tmp_path, cosmopedia):
    from huggingface_hub.errors import RevisionNotFoundError

    calls, sleeps = [], []

    def missing(repo, path, **kw):
        calls.append(path)
        error = RevisionNotFoundError.__new__(RevisionNotFoundError)  # needs no HTTP response
        Exception.__init__(error, "no such revision")
        raise error

    monkeypatch.setattr("huggingface_hub.hf_hub_download", missing)
    monkeypatch.setattr(fetch.time, "sleep", sleeps.append)
    with pytest.raises(RevisionNotFoundError):
        HubFetcher(tmp_path).fetch(cosmopedia, "x.parquet")
    assert len(calls) == 1 and not sleeps


def test_retries_outlast_a_several_minute_outage(monkeypatch, tmp_path, cosmopedia):
    sleeps = []
    monkeypatch.setattr(
        "huggingface_hub.hf_hub_download",
        lambda repo, path, **kw: (_ for _ in ()).throw(ConnectionError("down")),
    )
    monkeypatch.setattr(fetch.time, "sleep", sleeps.append)
    with pytest.raises(ConnectionError):
        HubFetcher(tmp_path).fetch(cosmopedia, "x.parquet")
    assert sum(sleeps) >= 10 * 60 and max(sleeps) <= 5 * 60


def test_a_file_already_on_disk_is_used_without_the_network(monkeypatch, tmp_path, cosmopedia):
    local = tmp_path / "cosmopedia" / "data" / "a.parquet"
    local.parent.mkdir(parents=True)
    local.write_bytes(b"x")

    def no_network(*a, **kw):
        raise AssertionError("downloaded a file that was already on disk")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", no_network)
    assert HubFetcher(tmp_path).fetch(cosmopedia, "data/a.parquet") == local


def test_close_does_not_wait_for_a_running_prefetch(monkeypatch, tmp_path, cosmopedia):
    import threading

    release = threading.Event()
    monkeypatch.setattr(
        "huggingface_hub.hf_hub_download",
        lambda repo, path, **kw: release.wait(30) and str(tmp_path / path),
    )
    fetcher = HubFetcher(tmp_path)
    fetcher.prefetch(cosmopedia, "big.parquet")
    started = time.monotonic()
    fetcher.close()
    assert time.monotonic() - started < 1
    assert all(t.daemon for t in threading.enumerate() if t.name.startswith("prefetch"))
    release.set()
