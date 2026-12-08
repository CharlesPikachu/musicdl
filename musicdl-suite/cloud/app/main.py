"""musicdl cloud API - HTTP bridge around the local musicdl Python library."""
from __future__ import annotations

import mimetypes
import os
import uuid
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .tasks import SearchEntry, store

app = FastAPI(title="musicdl cloud API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


# ---------------- auth ----------------
def verify_token(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    token: str | None = Query(default=None),
) -> None:
    if not config.API_TOKEN:
        return
    presented = x_api_key or token or ""
    if presented != config.API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid API token")


# ---------------- models ----------------
class SearchRequest(BaseModel):
    keyword: str | None = None
    playlist_url: str | None = None
    sources: list[str] | None = None


class DownloadRequest(BaseModel):
    search_id: str
    selections: dict[str, list[int]]


class PlaylistDownloadRequest(BaseModel):
    playlist_url: str
    sources: list[str] | None = None


# ---------------- health / config ----------------
@app.get("/api/health")
def health():
    return {"ok": True, "service": "musicdl-cloud"}


@app.get("/api/config", dependencies=[Depends(verify_token)])
def get_config():
    return {
        "sources": config.DEFAULT_MUSIC_SOURCES,
        "work_dir": config.WORK_DIR.name,
        "needs_token": bool(config.API_TOKEN),
    }


# ---------------- search ----------------
@app.post("/api/search", dependencies=[Depends(verify_token)])
def search(req: SearchRequest):
    if not req.keyword and not req.playlist_url:
        raise HTTPException(400, "keyword or playlist_url is required")
    if req.keyword and req.playlist_url:
        raise HTTPException(400, "keyword and playlist_url cannot be used together")

    sources = req.sources or config.DEFAULT_MUSIC_SOURCES
    client = store.get_client(sources)
    try:
        if req.playlist_url:
            songs = client.parseplaylist(req.playlist_url) or []
            results: dict[str, list[Any]] = {"Playlist": list(songs)}
        else:
            raw = client.search(req.keyword) or {}
            results = {str(k): list(v or []) for k, v in raw.items()}
    except Exception as exc:
        raise HTTPException(500, f"Search failed: {exc}") from exc

    entry = SearchEntry(
        search_id=uuid.uuid4().hex,
        keyword=req.keyword,
        playlist_url=req.playlist_url,
        sources=sources,
        results=results,
    )
    store.put_search(entry)
    return entry.public()


# ---------------- download ----------------
@app.post("/api/download", dependencies=[Depends(verify_token)])
def download(req: DownloadRequest):
    entry = store.get_search(req.search_id)
    if not entry:
        raise HTTPException(404, "Search result expired or not found")

    selected: list[Any] = []
    for source, indices in req.selections.items():
        songs = entry.results.get(source, [])
        for index in indices:
            if 0 <= index < len(songs):
                selected.append(songs[index])

    if not selected:
        raise HTTPException(400, "No songs selected")

    task = store.new_task(req.search_id, entry.sources, len(selected))
    store.submit(task, selected)
    return {"task_id": task.task_id, "queued": len(selected)}


@app.post("/api/download-playlist", dependencies=[Depends(verify_token)])
def download_playlist(req: PlaylistDownloadRequest):
    sources = req.sources or config.DEFAULT_MUSIC_SOURCES
    client = store.get_client(sources)
    try:
        songs = client.parseplaylist(req.playlist_url) or []
    except Exception as exc:
        raise HTTPException(500, f"Playlist parse failed: {exc}") from exc
    if not songs:
        raise HTTPException(404, "No songs found in playlist")

    entry = SearchEntry(
        search_id=uuid.uuid4().hex,
        keyword=None,
        playlist_url=req.playlist_url,
        sources=sources,
        results={"Playlist": list(songs)},
    )
    store.put_search(entry)
    task = store.new_task(entry.search_id, sources, len(songs))
    store.submit(task, list(songs))
    return {"task_id": task.task_id, "queued": len(songs), "search_id": entry.search_id}


# ---------------- tasks ----------------
@app.get("/api/tasks", dependencies=[Depends(verify_token)])
def list_tasks():
    return {"tasks": store.list_tasks()}


@app.get("/api/tasks/{task_id}", dependencies=[Depends(verify_token)])
def get_task(task_id: str):
    task = store.get_task(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    return task.public()


# ---------------- files ----------------
@app.get("/api/files", dependencies=[Depends(verify_token)])
def list_files():
    files = []
    for path in sorted(config.WORK_DIR.rglob("*")):
        if path.is_file():
            files.append({
                "name": path.name,
                "path": str(path.relative_to(config.WORK_DIR)).replace("\\", "/"),
                "size": path.stat().st_size,
            })
    return {"files": files[:500]}


@app.get("/api/files/download")
def download_file(path: str, token: str | None = Query(default=None)):
    if config.API_TOKEN and token != config.API_TOKEN:
        raise HTTPException(401, "Invalid API token")
    target = (config.WORK_DIR / path).resolve()
    if config.WORK_DIR not in target.parents and target != config.WORK_DIR:
        raise HTTPException(400, "Invalid path")
    if not target.is_file():
        raise HTTPException(404, "File not found")
    media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    return FileResponse(target, filename=target.name, media_type=media_type)


# ---------------- web UI ----------------
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
