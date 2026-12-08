"""Search cache and background download task manager."""
from __future__ import annotations

import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from . import config


def serialize_song(song: Any) -> dict:
    """Convert a musicdl SongInfo (object or dict) into a JSON-safe dict."""
    if isinstance(song, dict):
        raw = dict(song)
    else:
        raw = {}
        preferred = (
            "title", "songname", "name", "singer", "artist", "album",
            "source", "url", "duration", "song_id", "id", "mid", "hash",
            "filename", "file_path", "cover", "cover_url", "lyric",
        )
        for key in preferred:
            if hasattr(song, key):
                raw[key] = getattr(song, key)
        if hasattr(song, "model_dump"):
            try:
                raw.update(song.model_dump())
            except Exception:
                pass
        elif hasattr(song, "__dict__"):
            raw.update({k: v for k, v in song.__dict__.items() if not k.startswith("_")})

    result: dict[str, Any] = {}
    for key, value in raw.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            result[key] = value
        elif isinstance(value, (list, dict)):
            result[key] = value
        else:
            result[key] = str(value)

    # musicdl's SongInfo uses song_name/singers; expose common aliases so
    # clients do not need to know the upstream schema.
    if not result.get("title"):
        result["title"] = result.get("song_name") or result.get("name") or result.get("songname") or ""
    if isinstance(result.get("singers"), list):
        result["singer"] = ", ".join(str(x) for x in result["singers"])
    elif not result.get("singer"):
        result["singer"] = result.get("artist") or ""
    return result


@dataclass
class SearchEntry:
    search_id: str
    keyword: str | None
    playlist_url: str | None
    sources: list[str]
    results: dict[str, list[Any]]
    created_at: float = field(default_factory=time.time)

    def public(self) -> dict:
        return {
            "search_id": self.search_id,
            "keyword": self.keyword,
            "playlist_url": self.playlist_url,
            "sources": self.sources,
            "groups": {
                source: [serialize_song(song) for song in songs]
                for source, songs in self.results.items()
            },
            "created_at": self.created_at,
        }


@dataclass
class DownloadTask:
    task_id: str
    search_id: str | None
    sources: list[str]
    status: str = "queued"  # queued | running | success | failed
    message: str = ""
    total: int = 0
    succeeded: int = 0
    files: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def public(self) -> dict:
        return {
            "task_id": self.task_id,
            "search_id": self.search_id,
            "sources": self.sources,
            "status": self.status,
            "message": self.message,
            "total": self.total,
            "succeeded": self.succeeded,
            "files": self.files,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }


class Store:
    """Thread-safe in-memory store. Fine for a personal, single-instance server."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._searches: dict[str, SearchEntry] = {}
        self._tasks: dict[str, DownloadTask] = {}
        self._clients: dict[tuple[str, ...], Any] = {}
        self._pool = ThreadPoolExecutor(
            max_workers=config.MAX_DOWNLOAD_WORKERS,
            thread_name_prefix="musicdl-dl",
        )

    # ---------- clients ----------
    def get_client(self, sources: list[str]):
        key = tuple(sources)
        with self._lock:
            if key not in self._clients:
                from musicdl import musicdl

                self._clients[key] = musicdl.MusicClient(
                    music_sources=list(sources),
                    init_music_clients_cfg={
                        source: {
                            "work_dir": str(config.WORK_DIR),
                            "search_size_per_source": config.SEARCH_SIZE_PER_SOURCE,
                            "disable_print": True,
                        }
                        for source in sources
                    },
                )
            return self._clients[key]

    # ---------- searches ----------
    def put_search(self, entry: SearchEntry) -> None:
        with self._lock:
            self._searches[entry.search_id] = entry
            cutoff = time.time() - config.SEARCH_CACHE_TTL
            expired = [sid for sid, e in self._searches.items() if e.created_at < cutoff]
            for sid in expired:
                self._searches.pop(sid, None)

    def get_search(self, search_id: str) -> SearchEntry | None:
        with self._lock:
            entry = self._searches.get(search_id)
            if entry and time.time() - entry.created_at > config.SEARCH_CACHE_TTL:
                self._searches.pop(search_id, None)
                return None
            return entry

    # ---------- tasks ----------
    def new_task(self, search_id: str | None, sources: list[str], total: int) -> DownloadTask:
        task = DownloadTask(
            task_id=uuid.uuid4().hex,
            search_id=search_id,
            sources=list(sources),
            total=total,
        )
        with self._lock:
            self._tasks[task.task_id] = task
        return task

    def get_task(self, task_id: str) -> DownloadTask | None:
        with self._lock:
            return self._tasks.get(task_id)

    def list_tasks(self) -> list[dict]:
        with self._lock:
            tasks = sorted(self._tasks.values(), key=lambda t: t.created_at, reverse=True)
            return [t.public() for t in tasks[:100]]

    def submit(self, task: DownloadTask, selected: list[Any]) -> None:
        self._pool.submit(self._run, task, selected)

    def _run(self, task: DownloadTask, selected: list[Any]) -> None:
        with self._lock:
            task.status = "running"
            task.message = "Downloading"
        try:
            client = self.get_client(task.sources)
            result = client.download(song_infos=selected)
            with self._lock:
                task.succeeded = len(result) if isinstance(result, list) else 0
                task.files = [serialize_song(s).get("file_path", "") for s in (result or [])]
                task.files = [f for f in task.files if f]
                task.status = "success"
                task.message = f"Downloaded {task.succeeded}/{task.total}"
        except Exception as exc:
            with self._lock:
                task.status = "failed"
                task.message = str(exc)[:500]
                traceback.print_exc()
        finally:
            with self._lock:
                task.finished_at = time.time()


store = Store()
