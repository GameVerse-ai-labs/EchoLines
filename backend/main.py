"""Echo Lines FastAPI backend: names, scores, and leaderboard."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import db

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"
MEDIA = ROOT / "media"

NAME_RE = re.compile(r"^[\w][\w \-.]{0,23}$", re.UNICODE)
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CAMPAIGN_LEVELS = 10

app = FastAPI(title="Echo Lines", version="1.0.0")


@app.on_event("startup")
def startup() -> None:
    db.init_db()


class PlayerIn(BaseModel):
    name: str = Field(min_length=1, max_length=48)


class ScoreIn(BaseModel):
    playerId: str
    kind: str
    stars: int = Field(ge=1, le=3)
    level: int | None = None
    day: str | None = None
    pingsUsed: int | None = Field(default=None, ge=1, le=20)
    timeSeconds: float | None = Field(default=None, ge=0, le=3600)


def validate_name(name: str) -> str:
    cleaned = db.normalize_name(name)
    if not cleaned or not NAME_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Use 1–24 letters, numbers, spaces, dots, hyphens, or underscores.",
        )
    return cleaned


@app.get("/api/health")
def health() -> dict:
    try:
        db.ping()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Postgres is unavailable.") from exc
    return {"ok": True, "database": "postgres"}


@app.post("/api/players")
def create_player(body: PlayerIn) -> dict:
    name = validate_name(body.name)
    return db.register_or_resume(name)


@app.get("/api/players/{player_id}")
def read_player(player_id: str) -> dict:
    player = db.get_player(player_id)
    if not player:
        raise HTTPException(status_code=404, detail="Player not found.")
    return player


@app.post("/api/scores")
def submit_score(body: ScoreIn) -> dict:
    if body.kind == "campaign":
        if body.level is None or body.level < 0 or body.level >= CAMPAIGN_LEVELS:
            raise HTTPException(status_code=400, detail="Campaign level must be 0–9.")
        player = db.record_campaign(
            body.playerId, body.level, body.stars, body.pingsUsed, body.timeSeconds
        )
    elif body.kind == "daily":
        if not body.day or not DAY_RE.match(body.day):
            raise HTTPException(status_code=400, detail="Daily scores need a YYYY-MM-DD day.")
        player = db.record_daily(
            body.playerId, body.day, body.stars, body.pingsUsed, body.timeSeconds
        )
    else:
        raise HTTPException(status_code=400, detail="kind must be campaign or daily.")
    if not player:
        raise HTTPException(status_code=404, detail="Player not found.")
    return player


@app.get("/api/leaderboard")
def read_leaderboard() -> dict:
    return {"players": db.leaderboard()}


def static_root() -> Path:
    return DIST if (DIST / "index.html").exists() else FRONTEND


@app.get("/")
def index() -> FileResponse:
    return FileResponse(static_root() / "index.html")


@app.get("/tools")
def tools_page() -> FileResponse:
    page = static_root() / "tools.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Tools page is not built.")
    return FileResponse(page)


app.mount("/", StaticFiles(directory=static_root(), html=True), name="frontend")
