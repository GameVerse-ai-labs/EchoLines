from fastapi.testclient import TestClient

from backend.main import app


def client() -> TestClient:
    return TestClient(app)


def test_health_and_index():
    with client() as test_client:
        assert test_client.get("/api/health").json() == {"ok": True, "database": "postgres"}
        page = test_client.get("/")
        assert page.status_code == 200
        assert "Echo Lines" in page.text
        assert "player name" in page.text.lower()


def test_rejects_blank_and_invalid_names():
    with client() as test_client:
        assert test_client.post("/api/players", json={"name": "   "}).status_code == 400
        assert test_client.post("/api/players", json={"name": "@@@"}).status_code == 400


def test_register_resume_and_unique_names():
    with client() as test_client:
        first = test_client.post("/api/players", json={"name": "Ada Lovelace"}).json()
        assert first["created"] is True
        assert first["name"] == "Ada Lovelace"
        again = test_client.post("/api/players", json={"name": "  ada   lovelace "}).json()
        assert again["created"] is False
        assert again["id"] == first["id"]
        other = test_client.post("/api/players", json={"name": "Grace"}).json()
        assert other["id"] != first["id"]


def test_scores_keep_best_and_rank_all_players():
    with client() as test_client:
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        grace = test_client.post("/api/players", json={"name": "Grace"}).json()
        test_client.post("/api/players", json={"name": "Idle"})

        low = test_client.post(
            "/api/scores",
            json={"playerId": ada["id"], "kind": "campaign", "level": 0, "stars": 1, "pingsUsed": 3},
        ).json()
        assert low["totalStars"] == 1
        high = test_client.post(
            "/api/scores",
            json={"playerId": ada["id"], "kind": "campaign", "level": 0, "stars": 3, "pingsUsed": 1},
        ).json()
        assert high["stars"]["0"] == 3
        worse = test_client.post(
            "/api/scores",
            json={"playerId": ada["id"], "kind": "campaign", "level": 0, "stars": 2, "pingsUsed": 2},
        ).json()
        assert worse["stars"]["0"] == 3

        test_client.post(
            "/api/scores",
            json={"playerId": grace["id"], "kind": "campaign", "level": 0, "stars": 2, "pingsUsed": 2},
        )
        test_client.post(
            "/api/scores",
            json={
                "playerId": grace["id"],
                "kind": "daily",
                "day": "2026-12-21",
                "stars": 3,
                "pingsUsed": 1,
            },
        )

        board = test_client.get("/api/leaderboard").json()["players"]
        names = [row["name"] for row in board]
        assert names == ["Ada", "Grace", "Idle"]
        assert board[0]["totalStars"] == 3
        assert board[1]["dailyStars"] == 3
        assert board[1]["weeklyStars"] == 0
        assert board[2]["totalStars"] == 0
        assert [row["rank"] for row in board] == [1, 2, 3]


def test_leaderboard_ranks_fastest_completion_and_keeps_stars_without_times():
    with client() as test_client:
        swift = test_client.post("/api/players", json={"name": "Swift"}).json()
        steady = test_client.post("/api/players", json={"name": "Steady"}).json()
        legacy = test_client.post("/api/players", json={"name": "Legacy"}).json()
        idle = test_client.post("/api/players", json={"name": "Idle"}).json()

        test_client.post(
            "/api/scores",
            json={
                "playerId": swift["id"],
                "kind": "campaign",
                "level": 0,
                "stars": 1,
                "pingsUsed": 3,
                "timeSeconds": 4.2,
            },
        )
        faster = test_client.post(
            "/api/scores",
            json={
                "playerId": swift["id"],
                "kind": "campaign",
                "level": 0,
                "stars": 1,
                "pingsUsed": 3,
                "timeSeconds": 3.1,
            },
        ).json()
        assert faster["stars"]["0"] == 1
        test_client.post(
            "/api/scores",
            json={
                "playerId": steady["id"],
                "kind": "campaign",
                "level": 0,
                "stars": 3,
                "pingsUsed": 1,
                "timeSeconds": 9.5,
            },
        )
        test_client.post(
            "/api/scores",
            json={"playerId": legacy["id"], "kind": "campaign", "level": 0, "stars": 3, "pingsUsed": 1},
        )

        board = test_client.get("/api/leaderboard").json()["players"]
        assert [row["name"] for row in board] == ["Swift", "Steady", "Legacy", "Idle"]
        assert board[0]["completionSeconds"] == 3.1
        assert board[1]["completionSeconds"] == 9.5
        assert board[1]["totalStars"] == 3
        assert board[2]["completionSeconds"] is None
        assert board[2]["totalStars"] == 3
        assert board[3]["completionSeconds"] is None
        assert board[3]["id"] == idle["id"]

        tied_a = test_client.post("/api/players", json={"name": "Tie A"}).json()
        tied_b = test_client.post("/api/players", json={"name": "Tie B"}).json()
        test_client.post(
            "/api/scores",
            json={
                "playerId": tied_a["id"],
                "kind": "campaign",
                "level": 1,
                "stars": 2,
                "timeSeconds": 5,
            },
        )
        test_client.post(
            "/api/scores",
            json={
                "playerId": tied_b["id"],
                "kind": "campaign",
                "level": 1,
                "stars": 3,
                "timeSeconds": 5,
            },
        )
        names = [row["name"] for row in test_client.get("/api/leaderboard").json()["players"]]
        assert names.index("Tie B") < names.index("Tie A")


def test_weekly_scores_keep_best_and_reject_bad_weeks():
    with client() as test_client:
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        grace = test_client.post("/api/players", json={"name": "Grace"}).json()
        first = test_client.post(
            "/api/scores",
            json={
                "playerId": ada["id"],
                "kind": "weekly",
                "week": "2026-W52",
                "stars": 1,
                "pingsUsed": 3,
            },
        ).json()
        assert first["weekly"]["2026-W52"] == 1
        assert first["weeklyStars"] == 1
        better = test_client.post(
            "/api/scores",
            json={
                "playerId": ada["id"],
                "kind": "weekly",
                "week": "2026-W52",
                "stars": 3,
                "pingsUsed": 1,
            },
        ).json()
        assert better["weekly"]["2026-W52"] == 3
        worse = test_client.post(
            "/api/scores",
            json={
                "playerId": ada["id"],
                "kind": "weekly",
                "week": "2026-W52",
                "stars": 2,
                "pingsUsed": 2,
            },
        ).json()
        assert worse["weekly"]["2026-W52"] == 3

        test_client.post(
            "/api/scores",
            json={
                "playerId": grace["id"],
                "kind": "weekly",
                "week": "2026-W52",
                "stars": 2,
                "pingsUsed": 2,
            },
        )
        board = test_client.get("/api/leaderboard").json()["players"]
        assert [row["name"] for row in board] == ["Ada", "Grace"]
        assert board[0]["weeklyStars"] == 3
        assert board[1]["weeklyStars"] == 2

        assert (
            test_client.post(
                "/api/scores",
                json={"playerId": ada["id"], "kind": "weekly", "week": "2026-52", "stars": 1},
            ).status_code
            == 400
        )
        assert (
            test_client.post(
                "/api/scores",
                json={"playerId": ada["id"], "kind": "weekly", "week": "2026-W54", "stars": 1},
            ).status_code
            == 400
        )


def test_test_players_stay_off_the_leaderboard():
    with client() as test_client:
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        browser = test_client.post("/api/players", json={"name": "Browser Check"}).json()
        deploy = test_client.post("/api/players", json={"name": "Deploy Check"}).json()
        assert browser["listed"] is False
        assert deploy["listed"] is False
        assert ada["listed"] is True
        board = test_client.get("/api/leaderboard").json()["players"]
        assert [row["name"] for row in board] == ["Ada"]
        report = test_client.post(
            "/api/feedback",
            json={"playerId": browser["id"], "kind": "bug", "message": "Public URL check"},
        ).json()
        assert report["playerName"] == "Browser Check"
        assert report["status"] == "open"


def test_echoes_pay_by_difficulty_and_buy_cosmetics():
    with client() as test_client:
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        assert ada["echoes"] == 0
        assert ada["cosmetics"]["color"] == "world"
        assert ada["cosmetics"]["shape"] == "circle"

        campaign = test_client.post(
            "/api/scores",
            json={"playerId": ada["id"], "kind": "campaign", "level": 0, "stars": 1, "pingsUsed": 3},
        ).json()
        assert campaign["echoesAwarded"] == 8
        better = test_client.post(
            "/api/scores",
            json={"playerId": ada["id"], "kind": "campaign", "level": 0, "stars": 3, "pingsUsed": 1},
        ).json()
        assert better["echoesAwarded"] == 16
        assert better["echoes"] == 24
        again = test_client.post(
            "/api/scores",
            json={"playerId": ada["id"], "kind": "campaign", "level": 0, "stars": 2, "pingsUsed": 2},
        ).json()
        assert again["echoesAwarded"] == 0
        assert again["echoes"] == 24

        daily = test_client.post(
            "/api/scores",
            json={
                "playerId": ada["id"],
                "kind": "daily",
                "day": "2026-12-21",
                "stars": 3,
                "pingsUsed": 1,
            },
        ).json()
        assert daily["echoesAwarded"] == 210
        weekly = test_client.post(
            "/api/scores",
            json={
                "playerId": ada["id"],
                "kind": "weekly",
                "week": "2026-W52",
                "stars": 3,
                "pingsUsed": 1,
            },
        ).json()
        assert weekly["echoesAwarded"] == 270
        assert weekly["echoes"] == 24 + 210 + 270

        shop = test_client.get("/api/shop").json()["items"]
        assert {item["id"] for item in shop} >= {"world", "cyan", "circle", "star"}
        poor = test_client.post("/api/players", json={"name": "Idle"}).json()
        assert (
            test_client.post(
                "/api/shop/buy", json={"playerId": poor["id"], "itemId": "cyan"}
            ).status_code
            == 400
        )
        bought = test_client.post(
            "/api/shop/buy", json={"playerId": ada["id"], "itemId": "cyan"}
        ).json()
        assert "cyan" in bought["cosmetics"]["owned"]
        assert bought["echoes"] == weekly["echoes"] - 40
        equipped = test_client.post(
            "/api/shop/equip", json={"playerId": ada["id"], "color": "cyan", "shape": "circle"}
        ).json()
        assert equipped["cosmetics"]["color"] == "cyan"
        blocked = test_client.post(
            "/api/shop/equip", json={"playerId": ada["id"], "shape": "star"}
        )
        assert blocked.status_code == 400


def test_unknown_player_score():
    with client() as test_client:
        res = test_client.post(
            "/api/scores",
            json={"playerId": "missing", "kind": "campaign", "level": 0, "stars": 1},
        )
        assert res.status_code == 404


def test_feedback_reports_start_open_and_can_change_status():
    with client() as test_client:
        page = test_client.get("/")
        assert "FEEDBACK" in page.text
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        created = test_client.post(
            "/api/feedback",
            json={
                "playerId": ada["id"],
                "kind": "bug",
                "message": "Level 1 ping does not light the walls.",
            },
        )
        assert created.status_code == 200
        report = created.json()
        assert report["status"] == "open"
        assert report["kind"] == "bug"
        assert report["playerName"] == "Ada"

        issue = test_client.post(
            "/api/feedback",
            json={
                "playerId": ada["id"],
                "kind": "issue",
                "message": "The menu music is too loud.",
            },
        ).json()
        assert issue["status"] == "open"
        assert issue["kind"] == "issue"

        listed = test_client.get("/api/feedback", params={"status": "open"}).json()["reports"]
        assert {row["id"] for row in listed} == {report["id"], issue["id"]}

        moved = test_client.patch(
            f"/api/feedback/{report['id']}", json={"status": "in_progress"}
        ).json()
        assert moved["status"] == "in_progress"
        closed = test_client.patch(
            f"/api/feedback/{report['id']}", json={"status": "closed"}
        ).json()
        assert closed["status"] == "closed"
        assert closed["fix"] is None
        still_open = test_client.get("/api/feedback", params={"status": "open"}).json()["reports"]
        assert [row["id"] for row in still_open] == [issue["id"]]


def test_closed_feedback_can_store_the_fix():
    with client() as test_client:
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        report = test_client.post(
            "/api/feedback",
            json={"playerId": ada["id"], "kind": "issue", "message": "Add a weekly echo."},
        ).json()
        other = test_client.post(
            "/api/feedback",
            json={"playerId": ada["id"], "kind": "bug", "message": "Leave this report alone."},
        ).json()
        fix = {
            "pullRequestUrl": "https://github.com/GameVerse-ai-labs/EchoLines/pull/4",
            "mergeCommit": "9c700f3ac6d3d24954063db08548245b4f93b376",
            "featureCommit": "1ef77624a08498a3e46389a0d82fce4bf8b929b4",
            "changedFiles": ["frontend/src/weekly.ts", "migrations/003_weekly.sql"],
        }
        blocked = test_client.patch(f"/api/feedback/{report['id']}", json={"fix": fix})
        assert blocked.status_code == 400
        closed = test_client.patch(
            f"/api/feedback/{report['id']}", json={"status": "closed", "fix": fix}
        ).json()
        assert closed["status"] == "closed"
        assert closed["fix"] == fix
        again = test_client.get(f"/api/feedback/{report['id']}").json()
        assert again["status"] == "closed"
        assert again["fix"]["mergeCommit"] == fix["mergeCommit"]
        untouched = test_client.get(f"/api/feedback/{other['id']}").json()
        assert untouched["status"] == "open"
        assert untouched["fix"] is None
        assert untouched["message"] == "Leave this report alone."


def test_feedback_rejects_bad_input():
    with client() as test_client:
        ada = test_client.post("/api/players", json={"name": "Ada"}).json()
        assert (
            test_client.post(
                "/api/feedback",
                json={"playerId": ada["id"], "kind": "bug", "message": "   "},
            ).status_code
            == 400
        )
        assert (
            test_client.post(
                "/api/feedback",
                json={"playerId": ada["id"], "kind": "wish", "message": "More levels"},
            ).status_code
            == 400
        )
        assert (
            test_client.post(
                "/api/feedback",
                json={"playerId": "missing", "kind": "bug", "message": "Broken"},
            ).status_code
            == 404
        )
        report = test_client.post(
            "/api/feedback",
            json={"playerId": ada["id"], "kind": "bug", "message": "Broken wall"},
        ).json()
        assert (
            test_client.patch(
                f"/api/feedback/{report['id']}", json={"status": "done"}
            ).status_code
            == 400
        )
        test_client.patch(f"/api/feedback/{report['id']}", json={"status": "closed"})
        assert (
            test_client.patch(
                f"/api/feedback/{report['id']}",
                json={
                    "fix": {
                        "pullRequestUrl": "https://example.com/pull/4",
                        "mergeCommit": "9c700f3ac6d3d24954063db08548245b4f93b376",
                        "featureCommit": "1ef77624a08498a3e46389a0d82fce4bf8b929b4",
                        "changedFiles": ["frontend/src/weekly.ts"],
                    }
                },
            ).status_code
            == 400
        )
