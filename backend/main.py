"""Echo Lines FastAPI backend: names, scores, leaderboard, and feedback."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import db, economy

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"
MEDIA = ROOT / "media"

NAME_RE = re.compile(r"^[\w][\w \-.]{0,23}$", re.UNICODE)
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WEEK_RE = re.compile(r"^(\d{4})-W(\d{2})$")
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
    week: str | None = None
    pingsUsed: int | None = Field(default=None, ge=1, le=20)
    timeSeconds: float | None = Field(default=None, ge=0, le=3600)


class FeedbackIn(BaseModel):
    playerId: str
    kind: str
    message: str = Field(min_length=1, max_length=2000)


class FeedbackFixIn(BaseModel):
    pullRequestUrl: str
    mergeCommit: str
    featureCommit: str
    changedFiles: list[str] = Field(min_length=1, max_length=200)


class FeedbackStatusIn(BaseModel):
    status: str | None = None
    fix: FeedbackFixIn | None = None


class ShopBuyIn(BaseModel):
    playerId: str
    itemId: str


class ShopEquipIn(BaseModel):
    playerId: str
    color: str | None = None
    shape: str | None = None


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
    elif body.kind == "weekly":
        match = WEEK_RE.match(body.week or "")
        week_number = int(match.group(2)) if match else 0
        if not match or week_number < 1 or week_number > 53:
            raise HTTPException(status_code=400, detail="Weekly scores need a YYYY-Www week.")
        player = db.record_weekly(
            body.playerId, body.week or "", body.stars, body.pingsUsed, body.timeSeconds
        )
    else:
        raise HTTPException(status_code=400, detail="kind must be campaign, daily, or weekly.")
    if not player:
        raise HTTPException(status_code=404, detail="Player not found.")
    return player


@app.get("/api/leaderboard")
def read_leaderboard() -> dict:
    return {"players": db.leaderboard()}


@app.get("/api/shop")
def read_shop() -> dict:
    return {"items": economy.catalog()}


@app.post("/api/shop/buy")
def buy_shop_item(body: ShopBuyIn) -> dict:
    try:
        return db.buy_cosmetic(body.playerId, body.itemId)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Player not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/shop/equip")
def equip_shop_item(body: ShopEquipIn) -> dict:
    try:
        return db.equip_cosmetic(body.playerId, body.color, body.shape)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Player not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def validate_feedback_message(message: str) -> str:
    cleaned = " ".join(message.strip().split())
    if not cleaned:
        raise HTTPException(status_code=400, detail="Describe the bug or issue.")
    if len(cleaned) > 2000:
        raise HTTPException(status_code=400, detail="Feedback must be 2000 characters or fewer.")
    return cleaned


@app.post("/api/feedback")
def create_feedback(body: FeedbackIn) -> dict:
    if body.kind not in db.FEEDBACK_KINDS:
        raise HTTPException(status_code=400, detail="kind must be bug or issue.")
    report = db.create_feedback(body.playerId, body.kind, validate_feedback_message(body.message))
    if not report:
        raise HTTPException(status_code=404, detail="Player not found.")
    return report


@app.get("/api/feedback")
def read_feedback(status: str | None = None) -> dict:
    if status and status not in db.FEEDBACK_STATUSES:
        raise HTTPException(status_code=400, detail="status must be open, in_progress, or closed.")
    return {"reports": db.list_feedback(status)}


@app.get("/api/feedback/{report_id}")
def read_feedback_report(report_id: str) -> dict:
    report = db.get_feedback(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Feedback report not found.")
    return report


COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
PR_URL_RE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/pull/\d+$")
FILE_RE = re.compile(r"^[A-Za-z0-9._/-]+$")


def validate_feedback_fix(fix: FeedbackFixIn) -> dict:
    if not PR_URL_RE.match(fix.pullRequestUrl):
        raise HTTPException(status_code=400, detail="pullRequestUrl must be a GitHub pull request URL.")
    if not COMMIT_RE.match(fix.mergeCommit) or not COMMIT_RE.match(fix.featureCommit):
        raise HTTPException(status_code=400, detail="Commits must be 40-character lowercase SHAs.")
    files: list[str] = []
    for path in fix.changedFiles:
        cleaned = path.strip()
        if (
            not cleaned
            or cleaned.startswith("/")
            or ".." in cleaned.split("/")
            or not FILE_RE.match(cleaned)
        ):
            raise HTTPException(status_code=400, detail="changedFiles must be repository paths.")
        if cleaned not in files:
            files.append(cleaned)
    if not files:
        raise HTTPException(status_code=400, detail="changedFiles must list the files from the fix.")
    return {
        "pullRequestUrl": fix.pullRequestUrl,
        "mergeCommit": fix.mergeCommit,
        "featureCommit": fix.featureCommit,
        "changedFiles": files,
    }


@app.patch("/api/feedback/{report_id}")
def patch_feedback_status(report_id: str, body: FeedbackStatusIn) -> dict:
    if body.status is None and body.fix is None:
        raise HTTPException(status_code=400, detail="Provide a status, a fix, or both.")
    if body.status is not None and body.status not in db.FEEDBACK_STATUSES:
        raise HTTPException(status_code=400, detail="status must be open, in_progress, or closed.")
    fix = validate_feedback_fix(body.fix) if body.fix else None
    try:
        report = db.update_feedback(report_id, status=body.status, fix=fix)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not report:
        raise HTTPException(status_code=404, detail="Feedback report not found.")
    return report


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
