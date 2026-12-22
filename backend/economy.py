"""Echo currency, cosmetic catalog, and weekly payout difficulty."""

from __future__ import annotations

from datetime import date

WEEKLY_EPOCH = date(2026, 12, 21)
UNLISTED_NAME_KEYS = frozenset({"browser check", "deploy check"})

DEFAULT_COLOR = "world"
DEFAULT_SHAPE = "circle"

COSMETICS = (
    {"id": "world", "slot": "color", "name": "World glow", "cost": 0, "hue": None},
    {"id": "cyan", "slot": "color", "name": "Cyan", "cost": 40, "hue": 190},
    {"id": "gold", "slot": "color", "name": "Gold", "cost": 40, "hue": 45},
    {"id": "rose", "slot": "color", "name": "Rose", "cost": 40, "hue": 330},
    {"id": "lime", "slot": "color", "name": "Lime", "cost": 40, "hue": 120},
    {"id": "violet", "slot": "color", "name": "Violet", "cost": 55, "hue": 280},
    {"id": "circle", "slot": "shape", "name": "Circle", "cost": 0, "hue": None},
    {"id": "diamond", "slot": "shape", "name": "Diamond", "cost": 50, "hue": None},
    {"id": "square", "slot": "shape", "name": "Square", "cost": 50, "hue": None},
    {"id": "ring", "slot": "shape", "name": "Ring", "cost": 50, "hue": None},
    {"id": "star", "slot": "shape", "name": "Star", "cost": 70, "hue": None},
)

COSMETIC_BY_ID = {item["id"]: item for item in COSMETICS}


def weekly_tier(week: str) -> int:
    year_text, week_text = week.split("-W")
    monday = date.fromisocalendar(int(year_text), int(week_text), 1)
    weeks = (monday - WEEKLY_EPOCH).days // 7
    return max(0, weeks)


def campaign_echoes(level: int, stars: int) -> int:
    return (8 + level * 6) * stars


def daily_echoes(stars: int) -> int:
    return 70 * stars


def weekly_echoes(week: str, stars: int) -> int:
    tier = min(weekly_tier(week), 6)
    return (90 + tier * 20) * stars


def payout(kind: str, stars: int, level: int | None = None, week: str | None = None) -> int:
    if kind == "campaign":
        if level is None:
            raise ValueError("Campaign payout needs a level.")
        return campaign_echoes(level, stars)
    if kind == "daily":
        return daily_echoes(stars)
    if kind == "weekly":
        if not week:
            raise ValueError("Weekly payout needs a week.")
        return weekly_echoes(week, stars)
    raise ValueError("Unknown echo payout kind.")


def catalog() -> list[dict]:
    return [dict(item) for item in COSMETICS]
