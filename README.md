# Echo Lines

A port of the original browser game [y3shw8nth/echo-lines](https://github.com/y3shw8nth/echo-lines) into this GameVerse repo. Gameplay is unchanged: ping the dark maze, trace to the exit, keep your stars. This copy adds a required player name and a shared leaderboard.

The public original repo and its GitHub Pages site are not part of this project and were left unchanged.

## Stack

- Web game and web tools: TypeScript, built to static files
- API: Python FastAPI
- Database: Postgres
- Runtime: Docker Compose (`web`, `backend`, `tools`, `postgres`)

## Run with Docker

```bash
docker compose up --build
```

- Game: http://127.0.0.1:8080
- Web tools: http://127.0.0.1:8080/tools
- API: http://127.0.0.1:8000
- Postgres: `localhost:5432` (`echolines` / `echolines`, database `echolines`)

CLI tools:

```bash
docker compose run --rm tools python -m tools.cli health
docker compose run --rm tools python -m tools.cli leaderboard
docker compose run --rm tools python -m tools.cli pytest
```

## Names and leaderboard

Every player must enter a name before the menu, campaign, or Daily Echo. Names are 1–24 characters: letters, numbers, spaces, dots, hyphens, or underscores.

- A new name creates a player in Postgres.
- The same name (ignoring case and extra spaces) resumes that player and their saved stars.
- Campaign stars and Daily Echo stars are stored per player. Only a better star count replaces an older one.
- The leaderboard lists every registered player, ranked by campaign stars, then Daily Echo stars, then name.

The backend reads `DATABASE_URL`. Docker Compose sets it to the Postgres service.

## Original rules

| Action | Touch | Keyboard |
|---|---|---|
| Ping | Tap | Space |
| Move | Drag | Arrow keys / WASD |

1 ping = ★★★, 2 = ★★, more = ★. Walls, creatures, and hidden traps kill on touch.
