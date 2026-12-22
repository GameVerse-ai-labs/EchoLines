"""Postgres persistence for player names, scores, and feedback reports."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "migrations"


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is required and must point at Postgres.")
    return url


def connect() -> psycopg.Connection:
    return psycopg.connect(database_url(), row_factory=dict_row)


def init_db() -> None:
    files = sorted(MIGRATIONS.glob("*.sql"))
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in files:
            if path.name in done:
                continue
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
        conn.commit()


def ping() -> bool:
    with connect() as conn:
        conn.execute("SELECT 1")
    return True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_name(name: str) -> str:
    return " ".join(name.strip().split())


def name_key(name: str) -> str:
    return normalize_name(name).casefold()


def player_payload(conn: psycopg.Connection, player_id: str) -> dict | None:
    row = conn.execute("SELECT id, name FROM players WHERE id = %s", (player_id,)).fetchone()
    if not row:
        return None
    stars = {
        str(r["level"]): r["stars"]
        for r in conn.execute(
            "SELECT level, stars FROM campaign_scores WHERE player_id = %s", (player_id,)
        )
    }
    daily = {
        r["day"]: r["stars"]
        for r in conn.execute(
            "SELECT day, stars FROM daily_scores WHERE player_id = %s", (player_id,)
        )
    }
    weekly = {
        r["week"]: r["stars"]
        for r in conn.execute(
            "SELECT week, stars FROM weekly_scores WHERE player_id = %s", (player_id,)
        )
    }
    return {
        "id": row["id"],
        "name": row["name"],
        "stars": stars,
        "daily": daily,
        "weekly": weekly,
        "totalStars": sum(stars.values()),
        "dailyStars": sum(daily.values()),
        "weeklyStars": sum(weekly.values()),
    }


def register_or_resume(name: str) -> dict:
    cleaned = normalize_name(name)
    key = name_key(cleaned)
    with connect() as conn:
        existing = conn.execute(
            "SELECT id FROM players WHERE name_key = %s", (key,)
        ).fetchone()
        if existing:
            payload = player_payload(conn, existing["id"])
            assert payload is not None
            payload["created"] = False
            return payload
        player_id = str(uuid.uuid4())
        try:
            conn.execute(
                "INSERT INTO players (id, name, name_key, created_at) VALUES (%s, %s, %s, %s)",
                (player_id, cleaned, key, _now()),
            )
            conn.commit()
        except UniqueViolation:
            conn.rollback()
            existing = conn.execute(
                "SELECT id FROM players WHERE name_key = %s", (key,)
            ).fetchone()
            assert existing is not None
            payload = player_payload(conn, existing["id"])
            assert payload is not None
            payload["created"] = False
            return payload
        payload = player_payload(conn, player_id)
        assert payload is not None
        payload["created"] = True
        return payload


def get_player(player_id: str) -> dict | None:
    with connect() as conn:
        return player_payload(conn, player_id)


def record_campaign(
    player_id: str, level: int, stars: int, pings_used: int | None, time_seconds: float | None
) -> dict | None:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM players WHERE id = %s", (player_id,)).fetchone():
            return None
        current = conn.execute(
            "SELECT stars FROM campaign_scores WHERE player_id = %s AND level = %s",
            (player_id, level),
        ).fetchone()
        if current is None or stars > current["stars"]:
            conn.execute(
                """
                INSERT INTO campaign_scores
                    (player_id, level, stars, pings_used, time_seconds, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (player_id, level) DO UPDATE SET
                    stars = EXCLUDED.stars,
                    pings_used = EXCLUDED.pings_used,
                    time_seconds = EXCLUDED.time_seconds,
                    updated_at = EXCLUDED.updated_at
                """,
                (player_id, level, stars, pings_used, time_seconds, _now()),
            )
            conn.commit()
        return player_payload(conn, player_id)


def record_daily(
    player_id: str, day: str, stars: int, pings_used: int | None, time_seconds: float | None
) -> dict | None:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM players WHERE id = %s", (player_id,)).fetchone():
            return None
        current = conn.execute(
            "SELECT stars FROM daily_scores WHERE player_id = %s AND day = %s",
            (player_id, day),
        ).fetchone()
        if current is None or stars > current["stars"]:
            conn.execute(
                """
                INSERT INTO daily_scores
                    (player_id, day, stars, pings_used, time_seconds, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (player_id, day) DO UPDATE SET
                    stars = EXCLUDED.stars,
                    pings_used = EXCLUDED.pings_used,
                    time_seconds = EXCLUDED.time_seconds,
                    updated_at = EXCLUDED.updated_at
                """,
                (player_id, day, stars, pings_used, time_seconds, _now()),
            )
            conn.commit()
        return player_payload(conn, player_id)


def record_weekly(
    player_id: str, week: str, stars: int, pings_used: int | None, time_seconds: float | None
) -> dict | None:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM players WHERE id = %s", (player_id,)).fetchone():
            return None
        current = conn.execute(
            "SELECT stars FROM weekly_scores WHERE player_id = %s AND week = %s",
            (player_id, week),
        ).fetchone()
        if current is None or stars > current["stars"]:
            conn.execute(
                """
                INSERT INTO weekly_scores
                    (player_id, week, stars, pings_used, time_seconds, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (player_id, week) DO UPDATE SET
                    stars = EXCLUDED.stars,
                    pings_used = EXCLUDED.pings_used,
                    time_seconds = EXCLUDED.time_seconds,
                    updated_at = EXCLUDED.updated_at
                """,
                (player_id, week, stars, pings_used, time_seconds, _now()),
            )
            conn.commit()
        return player_payload(conn, player_id)


def leaderboard() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT id FROM players").fetchall()
        entries = []
        for row in rows:
            payload = player_payload(conn, row["id"])
            if payload:
                entries.append(
                    {
                        "id": payload["id"],
                        "name": payload["name"],
                        "totalStars": payload["totalStars"],
                        "dailyStars": payload["dailyStars"],
                        "weeklyStars": payload["weeklyStars"],
                    }
                )
        entries.sort(
            key=lambda e: (
                -e["totalStars"],
                -e["dailyStars"],
                -e["weeklyStars"],
                e["name"].casefold(),
            )
        )
        for i, entry in enumerate(entries, start=1):
            entry["rank"] = i
        return entries


FEEDBACK_KINDS = ("bug", "issue")
FEEDBACK_STATUSES = ("open", "in_progress", "closed")
FEEDBACK_COLUMNS = """
    f.id, f.player_id, p.name AS player_name, f.kind, f.message, f.status,
    f.created_at, f.updated_at, f.pull_request_url, f.merge_commit,
    f.feature_commit, f.changed_files
"""


def feedback_payload(row: dict) -> dict:
    fix = None
    if row.get("pull_request_url"):
        files = row.get("changed_files") or []
        if isinstance(files, str):
            files = []
        fix = {
            "pullRequestUrl": row["pull_request_url"],
            "mergeCommit": row["merge_commit"],
            "featureCommit": row["feature_commit"],
            "changedFiles": list(files),
        }
    return {
        "id": row["id"],
        "playerId": row["player_id"],
        "playerName": row["player_name"],
        "kind": row["kind"],
        "message": row["message"],
        "status": row["status"],
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
        "fix": fix,
    }


def create_feedback(player_id: str, kind: str, message: str) -> dict | None:
    with connect() as conn:
        player = conn.execute("SELECT id, name FROM players WHERE id = %s", (player_id,)).fetchone()
        if not player:
            return None
        report_id = str(uuid.uuid4())
        now = _now()
        conn.execute(
            """
            INSERT INTO feedback_reports
                (id, player_id, kind, message, status, created_at, updated_at)
            VALUES (%s, %s, %s, %s, 'open', %s, %s)
            """,
            (report_id, player_id, kind, message, now, now),
        )
        conn.commit()
        row = conn.execute(
            f"""
            SELECT {FEEDBACK_COLUMNS}
            FROM feedback_reports f
            JOIN players p ON p.id = f.player_id
            WHERE f.id = %s
            """,
            (report_id,),
        ).fetchone()
        assert row is not None
        return feedback_payload(row)


def list_feedback(status: str | None = None) -> list[dict]:
    query = f"""
        SELECT {FEEDBACK_COLUMNS}
        FROM feedback_reports f
        JOIN players p ON p.id = f.player_id
    """
    params: tuple = ()
    if status:
        query += " WHERE f.status = %s"
        params = (status,)
    query += " ORDER BY f.created_at DESC"
    with connect() as conn:
        return [feedback_payload(row) for row in conn.execute(query, params)]


def get_feedback(report_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            f"""
            SELECT {FEEDBACK_COLUMNS}
            FROM feedback_reports f
            JOIN players p ON p.id = f.player_id
            WHERE f.id = %s
            """,
            (report_id,),
        ).fetchone()
        return feedback_payload(row) if row else None


def update_feedback_status(report_id: str, status: str) -> dict | None:
    return update_feedback(report_id, status=status)


def update_feedback(
    report_id: str,
    status: str | None = None,
    fix: dict | None = None,
) -> dict | None:
    from psycopg.types.json import Json

    with connect() as conn:
        current = conn.execute(
            "SELECT id, status FROM feedback_reports WHERE id = %s", (report_id,)
        ).fetchone()
        if not current:
            return None
        next_status = status or current["status"]
        if fix is not None and next_status != "closed":
            raise ValueError("A code fix can be stored only on a closed ticket.")
        if fix is None:
            conn.execute(
                "UPDATE feedback_reports SET status = %s, updated_at = %s WHERE id = %s",
                (next_status, _now(), report_id),
            )
        else:
            conn.execute(
                """
                UPDATE feedback_reports
                SET status = %s,
                    pull_request_url = %s,
                    merge_commit = %s,
                    feature_commit = %s,
                    changed_files = %s,
                    updated_at = %s
                WHERE id = %s
                """,
                (
                    next_status,
                    fix["pullRequestUrl"],
                    fix["mergeCommit"],
                    fix["featureCommit"],
                    Json(fix["changedFiles"]),
                    _now(),
                    report_id,
                ),
            )
        conn.commit()
    return get_feedback(report_id)


def reset_scores() -> None:
    with connect() as conn:
        conn.execute(
            "TRUNCATE feedback_reports, weekly_scores, campaign_scores, daily_scores, players CASCADE"
        )
        conn.commit()
