"""Where source parquet files come from: the `Fetcher` seam and the real Hugging Face fetcher."""

from __future__ import annotations

import queue
import random
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Protocol

from dndllm.corpus.config import SourceConfig, StreamConfig


class Fetcher(Protocol):
    def list_files(self, source: SourceConfig, stream: StreamConfig) -> list[str]:
        """Parquet files of one stream, as paths inside the dataset repo."""
        ...

    def fetch(self, source: SourceConfig, path: str) -> Path:
        """A local copy of one parquet file."""
        ...

    def prefetch(self, source: SourceConfig, path: str) -> None:
        """Hint: `path` is needed next; may start fetching it in the background."""
        ...


def _permanent(error: Exception) -> bool:
    """Errors that retrying cannot fix: wrong repo, revision or file, no access, bad request."""
    from huggingface_hub.errors import (
        DisabledRepoError,
        EntryNotFoundError,
        GatedRepoError,
        HfHubHTTPError,
        RepositoryNotFoundError,
        RevisionNotFoundError,
    )

    if isinstance(
        error,
        RepositoryNotFoundError
        | RevisionNotFoundError
        | EntryNotFoundError
        | GatedRepoError
        | DisabledRepoError,
    ):
        return True
    status = getattr(getattr(error, "response", None), "status_code", None)
    return (
        isinstance(error, HfHubHTTPError)
        and status is not None
        and 400 <= status < 500
        and status not in (408, 429)
    )


class HubFetcher:
    """Hugging Face datasets at a pinned revision; downloads resume, retry, and prefetch."""

    # waits between tries: 10 s doubling to a 5-minute cap, ~15 min in all, so a Wi-Fi drop or
    # a short Hub outage does not stop an hours-long unattended build
    BACKOFF = (10, 20, 40, 80, 160, 300, 300)

    def __init__(self, raw_dir: Path):
        self.raw_dir = raw_dir
        self._pending: dict[tuple[str, str], Future[Path]] = {}
        self._queue: queue.SimpleQueue = queue.SimpleQueue()
        # a daemon thread: an interrupted build exits at once instead of waiting for a download
        self._worker = threading.Thread(target=self._work, name="prefetch", daemon=True)
        self._worker.start()

    def list_files(self, source: SourceConfig, stream: StreamConfig) -> list[str]:
        from huggingface_hub import HfApi

        files = HfApi().list_repo_files(source.repo, repo_type="dataset", revision=source.revision)
        prefix = stream.path.rstrip("/") + "/"
        return [f for f in files if f.startswith(prefix) and f.endswith(".parquet")]

    def _download(self, source: SourceConfig, path: str) -> Path:
        local = self.raw_dir / source.name / path
        if local.exists():  # downloads land under a temporary name, so this file is complete
            return local
        from huggingface_hub import hf_hub_download

        def download() -> Path:
            return Path(
                hf_hub_download(
                    source.repo,
                    path,
                    repo_type="dataset",
                    revision=source.revision,
                    local_dir=self.raw_dir / source.name,
                )
            )

        for wait in self.BACKOFF:
            try:
                return download()
            except Exception as exc:
                if _permanent(exc):
                    raise
                time.sleep(wait * random.uniform(0.8, 1.0))
        return download()  # last try: let the error through

    def _work(self) -> None:
        while True:
            future, source, path = self._queue.get()
            if future is None:
                return
            if future.set_running_or_notify_cancel():
                try:
                    future.set_result(self._download(source, path))
                except BaseException as exc:  # handed to whoever fetches this file
                    future.set_exception(exc)

    def prefetch(self, source: SourceConfig, path: str) -> None:
        key = (source.name, path)
        if key not in self._pending:
            self._pending[key] = Future()
            self._queue.put((self._pending[key], source, path))

    def fetch(self, source: SourceConfig, path: str) -> Path:
        future = self._pending.pop((source.name, path), None)
        return future.result() if future else self._download(source, path)

    def close(self) -> None:
        """Cancel queued prefetches; a running one is abandoned (its thread is a daemon)."""
        for future in self._pending.values():
            future.cancel()
        self._pending.clear()
        self._queue.put((None, None, None))

    def __enter__(self) -> HubFetcher:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
