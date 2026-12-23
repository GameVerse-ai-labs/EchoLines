"""Postgres persistence for player names, scores, and feedback reports."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row

from backend import economy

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
        conn.execute(
            """
            UPDATE players
            SET listed = FALSE
            WHERE name_key IN ('browser check', 'deploy check')
            """
        )
        conn.commit()
    backfill_echoes()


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


def owned_cosmetics(conn: psycopg.Connection, player_id: str) -> list[str]:
    owned = [economy.DEFAULT_COLOR, economy.DEFAULT_SHAPE]
    for row in conn.execute(
        "SELECT item_id FROM player_cosmetics WHERE player_id = %s ORDER BY item_id",
        (player_id,),
    ):
        if row["item_id"] not in owned:
            owned.append(row["item_id"])
    return owned


def player_payload(conn: psycopg.Connection, player_id: str) -> dict | None:
    row = conn.execute(
        """
        SELECT id, name, echoes, echo_color, echo_shape, listed
        FROM players WHERE id = %s
        """,
        (player_id,),
    ).fetchone()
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
        "echoes": row["echoes"],
        "listed": row["listed"],
        "cosmetics": {
            "color": row["echo_color"],
            "shape": row["echo_shape"],
            "owned": owned_cosmetics(conn, player_id),
        },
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
        listed = key not in economy.UNLISTED_NAME_KEYS
        try:
            conn.execute(
                """
                INSERT INTO players (id, name, name_key, created_at, listed)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (player_id, cleaned, key, _now(), listed),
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


def _credit_echoes(
    conn: psycopg.Connection,
    player_id: str,
    kind: str,
    source_key: str,
    stars: int,
    level: int | None = None,
    week: str | None = None,
) -> int:
    amount = economy.payout(kind, stars, level=level, week=week)
    current = conn.execute(
        """
        SELECT stars, amount FROM echo_awards
        WHERE player_id = %s AND kind = %s AND source_key = %s
        """,
        (player_id, kind, source_key),
    ).fetchone()
    previous = current["amount"] if current else 0
    if current and stars <= current["stars"]:
        return 0
    delta = amount - previous
    conn.execute(
        """
        INSERT INTO echo_awards (player_id, kind, source_key, stars, amount)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (player_id, kind, source_key) DO UPDATE SET
            stars = EXCLUDED.stars,
            amount = EXCLUDED.amount
        """,
        (player_id, kind, source_key, stars, amount),
    )
    if delta:
        conn.execute(
            "UPDATE players SET echoes = echoes + %s WHERE id = %s",
            (delta, player_id),
        )
    return max(0, delta)


def _merged_clear(
    current: dict | None,
    stars: int,
    pings_used: int | None,
    time_seconds: float | None,
) -> dict | None:
    if current is None:
        return {"stars": stars, "pings_used": pings_used, "time_seconds": time_seconds}
    stars_up = stars > current["stars"]
    old_time = current["time_seconds"]
    time_up = time_seconds is not None and (old_time is None or time_seconds < old_time)
    if not stars_up and not time_up:
        return None
    return {
        "stars": stars if stars_up else current["stars"],
        "pings_used": pings_used if stars_up or time_up else current["pings_used"],
        "time_seconds": time_seconds if time_up else old_time,
    }


def completion_seconds(conn: psycopg.Connection, player_id: str) -> float | None:
    rows = conn.execute(
        """
        SELECT time_seconds FROM campaign_scores WHERE player_id = %s
        UNION ALL
        SELECT time_seconds FROM daily_scores WHERE player_id = %s
        UNION ALL
        SELECT time_seconds FROM weekly_scores WHERE player_id = %s
        """,
        (player_id, player_id, player_id),
    ).fetchall()
    if not rows or any(row["time_seconds"] is None for row in rows):
        return None
    return float(sum(row["time_seconds"] for row in rows))


def record_campaign(
    player_id: str, level: int, stars: int, pings_used: int | None, time_seconds: float | None
) -> dict | None:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM players WHERE id = %s", (player_id,)).fetchone():
            return None
        current = conn.execute(
            """
            SELECT stars, pings_used, time_seconds
            FROM campaign_scores WHERE player_id = %s AND level = %s
            """,
            (player_id, level),
        ).fetchone()
        awarded = 0
        saved = _merged_clear(current, stars, pings_used, time_seconds)
        if saved:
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
                (player_id, level, saved["stars"], saved["pings_used"], saved["time_seconds"], _now()),
            )
            if current is None or stars > current["stars"]:
                awarded = _credit_echoes(
                    conn, player_id, "campaign", str(level), stars, level=level
                )
            conn.commit()
        payload = player_payload(conn, player_id)
        if payload is not None:
            payload["echoesAwarded"] = awarded
        return payload


def record_daily(
    player_id: str, day: str, stars: int, pings_used: int | None, time_seconds: float | None
) -> dict | None:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM players WHERE id = %s", (player_id,)).fetchone():
            return None
        current = conn.execute(
            """
            SELECT stars, pings_used, time_seconds
            FROM daily_scores WHERE player_id = %s AND day = %s
            """,
            (player_id, day),
        ).fetchone()
        awarded = 0
        saved = _merged_clear(current, stars, pings_used, time_seconds)
        if saved:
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
                (player_id, day, saved["stars"], saved["pings_used"], saved["time_seconds"], _now()),
            )
            if current is None or stars > current["stars"]:
                awarded = _credit_echoes(conn, player_id, "daily", day, stars)
            conn.commit()
        payload = player_payload(conn, player_id)
        if payload is not None:
            payload["echoesAwarded"] = awarded
        return payload


def record_weekly(
    player_id: str, week: str, stars: int, pings_used: int | None, time_seconds: float | None
) -> dict | None:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM players WHERE id = %s", (player_id,)).fetchone():
            return None
        current = conn.execute(
            """
            SELECT stars, pings_used, time_seconds
            FROM weekly_scores WHERE player_id = %s AND week = %s
            """,
            (player_id, week),
        ).fetchone()
        awarded = 0
        saved = _merged_clear(current, stars, pings_used, time_seconds)
        if saved:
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
                (player_id, week, saved["stars"], saved["pings_used"], saved["time_seconds"], _now()),
            )
            if current is None or stars > current["stars"]:
                awarded = _credit_echoes(conn, player_id, "weekly", week, stars, week=week)
            conn.commit()
        payload = player_payload(conn, player_id)
        if payload is not None:
            payload["echoesAwarded"] = awarded
        return payload


def leaderboard() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT id FROM players WHERE listed").fetchall()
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
                        "completionSeconds": completion_seconds(conn, row["id"]),
                    }
                )
        entries.sort(
            key=lambda e: (
                e["completionSeconds"] is None,
                e["completionSeconds"] if e["completionSeconds"] is not None else 0,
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


def buy_cosmetic(player_id: str, item_id: str) -> dict:
    item = economy.COSMETIC_BY_ID.get(item_id)
    if not item:
        raise ValueError("That cosmetic is not in the shop.")
    if item["cost"] == 0:
        raise ValueError("That cosmetic is already free.")
    with connect() as conn:
        player = conn.execute(
            "SELECT id, echoes FROM players WHERE id = %s FOR UPDATE", (player_id,)
        ).fetchone()
        if not player:
            raise KeyError("Player not found.")
        owned = conn.execute(
            "SELECT 1 FROM player_cosmetics WHERE player_id = %s AND item_id = %s",
            (player_id, item_id),
        ).fetchone()
        if owned:
            raise ValueError("You already own that cosmetic.")
        if player["echoes"] < item["cost"]:
            raise ValueError("Not enough echoes.")
        conn.execute(
            "UPDATE players SET echoes = echoes - %s WHERE id = %s",
            (item["cost"], player_id),
        )
        conn.execute(
            """
            INSERT INTO player_cosmetics (player_id, item_id, bought_at)
            VALUES (%s, %s, %s)
            """,
            (player_id, item_id, _now()),
        )
        conn.commit()
        payload = player_payload(conn, player_id)
        assert payload is not None
        return payload


def equip_cosmetic(player_id: str, color: str | None, shape: str | None) -> dict:
    if color is None and shape is None:
        raise ValueError("Choose a color, a shape, or both.")
    with connect() as conn:
        player = conn.execute("SELECT id FROM players WHERE id = %s", (player_id,)).fetchone()
        if not player:
            raise KeyError("Player not found.")
        owned = set(owned_cosmetics(conn, player_id))
        if color is not None:
            item = economy.COSMETIC_BY_ID.get(color)
            if not item or item["slot"] != "color":
                raise ValueError("That color is not in the shop.")
            if color not in owned:
                raise ValueError("Buy that color before equipping it.")
            conn.execute("UPDATE players SET echo_color = %s WHERE id = %s", (color, player_id))
        if shape is not None:
            item = economy.COSMETIC_BY_ID.get(shape)
            if not item or item["slot"] != "shape":
                raise ValueError("That shape is not in the shop.")
            if shape not in owned:
                raise ValueError("Buy that shape before equipping it.")
            conn.execute("UPDATE players SET echo_shape = %s WHERE id = %s", (shape, player_id))
        conn.commit()
        payload = player_payload(conn, player_id)
        assert payload is not None
        return payload


def backfill_echoes() -> None:
    with connect() as conn:
        for row in conn.execute("SELECT player_id, level, stars FROM campaign_scores"):
            _credit_echoes(
                conn,
                row["player_id"],
                "campaign",
                str(row["level"]),
                row["stars"],
                level=row["level"],
            )
        for row in conn.execute("SELECT player_id, day, stars FROM daily_scores"):
            _credit_echoes(conn, row["player_id"], "daily", row["day"], row["stars"])
        for row in conn.execute("SELECT player_id, week, stars FROM weekly_scores"):
            _credit_echoes(
                conn, row["player_id"], "weekly", row["week"], row["stars"], week=row["week"]
            )
        conn.commit()


def reset_scores() -> None:
    with connect() as conn:
        conn.execute(
            """
            TRUNCATE echo_awards, player_cosmetics, feedback_reports, weekly_scores,
                campaign_scores, daily_scores, players CASCADE
            """
        )
        conn.commit()
