"""Configuration for the musicdl cloud API. All values are env-overridable."""
import os
from pathlib import Path

DEFAULT_SOURCES = [
    "MiguMusicClient",
    "NeteaseMusicClient",
    "QQMusicClient",
    "KuwoMusicClient",
    "QianqianMusicClient",
]


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


WORK_DIR = Path(os.getenv("MUSICDL_WORK_DIR", "./downloads")).resolve()
CACHE_DIR = Path(os.getenv("MUSICDL_CACHE_DIR", "./.cache")).resolve()
API_TOKEN = os.getenv("MUSICDL_API_TOKEN", "").strip()
DEFAULT_MUSIC_SOURCES = [
    s.strip()
    for s in os.getenv("MUSICDL_SOURCES", ",".join(DEFAULT_SOURCES)).split(",")
    if s.strip()
]
SEARCH_CACHE_TTL = _int("MUSICDL_SEARCH_CACHE_TTL", 1800)
MAX_DOWNLOAD_WORKERS = _int("MUSICDL_MAX_DOWNLOAD_WORKERS", 2)
SEARCH_SIZE_PER_SOURCE = _int("MUSICDL_SEARCH_SIZE_PER_SOURCE", 10)
HOST = os.getenv("MUSICDL_HOST", "0.0.0.0")
PORT = _int("MUSICDL_PORT", 8765)

WORK_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)
