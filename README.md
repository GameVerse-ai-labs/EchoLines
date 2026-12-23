# Echo Lines

A port of the original browser game [y3shw8nth/echo-lines](https://github.com/y3shw8nth/echo-lines) into this GameVerse repo. Gameplay is unchanged: ping the dark maze, trace to the exit, keep your stars. This copy adds a required player name and a shared leaderboard.

The public original repo and its GitHub Pages site are not part of this project and were left unchanged.

## Stack

- Shared game UI: TypeScript in `frontend/`, built to static files for every platform that plays the game
- Expo Go shell: `mobile/`, a WebView around that same frontend. It does not reimplement the game.
- API: Python FastAPI
- Database: Postgres
- Runtime: Docker Compose (`frontend`, `backend`, `tools`, `postgres`)

## Run with Docker

```bash
docker compose up --build
```

- Game: http://127.0.0.1:8080
- Tools: http://127.0.0.1:8080/tools
- API: http://127.0.0.1:8000
- Postgres: `localhost:5432` (`echolines` / `echolines`, database `echolines`)

CLI tools:

```bash
docker compose run --rm tools python -m tools.cli health
docker compose run --rm tools python -m tools.cli leaderboard
docker compose run --rm tools python -m tools.cli pytest
```

## Names and leaderboard

Every player must enter a name before the menu, campaign, Daily Echo, or Weekly Echo. Names are 1–24 characters: letters, numbers, spaces, dots, hyphens, or underscores.

- A new name creates a player in Postgres.
- The same name (ignoring case and extra spaces) resumes that player and their saved stars.
- Campaign stars, Daily Echo stars, and Weekly Echo stars are stored per player. Only a better star count replaces an older one. A faster clear of the same maze keeps the previous best stars and stores the faster time.
- The leaderboard ranks listed players by total completion time: the sum of each cleared maze's fastest recorded time. A lower total ranks higher.
- If two timed players have the same total time, the tie goes to more campaign stars, then Daily Echo stars, then Weekly Echo stars, then name.
- A player with no clears, or with any clear that has no recorded time, is untimed. Untimed players rank after every timed player, using the older stars order: campaign stars, then Daily Echo stars, then Weekly Echo stars, then name.
- The test names Browser Check and Deploy Check stay off the leaderboard. Their player rows and feedback reports are kept.

## Echoes and cosmetics

Clearing a maze awards echoes. Only a better star count on that maze pays more, and the extra echoes are the difference from the previous best.

| Clear | Echoes |
|---|---|
| Campaign level N (1–10) | `(8 + (N-1)×6) × stars` |
| Daily Echo | `70 × stars` |
| Weekly Echo | `(90 + tier×20) × stars`, with tier capped at 6 |

Weekly Echo is the hardest clear and pays the most. A 3-star weekly clear at tier 0 awards 270 echoes. A 3-star Daily Echo awards 210. The last campaign level awards 186 for 3 stars.

Players spend echoes in **SHOP** on the menu. World glow and the circle are free. Other colors cost 40 or 55 echoes. Diamond, square, and ring cost 50. Star costs 70. Bought colors and shapes stay with the player and change the spark drawn in the maze.

## Weekly Echo

Weekly Echo is a seeded maze, like Daily Echo, but it lasts for one ISO week. The week key is `YYYY-Www`, using the player's local date. Everyone in that week gets the same maze. A clear keeps the best star count for that week.

The maze starts harder than Daily Echo and gets harder each later week. The week of 2026-12-21 is tier 0. Each following week raises the tier by 1, and the tier stops growing at 6.

| Tier | Maze | Creatures | Shifting walls | Fake walls | Hidden traps | Mirror |
|---|---|---|---|---|---|---|
| 0 | 15×13 | 3 | 2 | 0 | 0 | no |
| 1 | 15×13 | 3 | 3 | 1 | 0 | no |
| 2 | 17×15 | 4 | 4 | 1 | 1 | no |
| 3 | 17×15 | 4 | 5 | 2 | 2 | no |
| 4 | 19×15 | 5 | 6 | 2 | 3 | yes |
| 5 | 19×17 | 5 | 7 | 3 | 4 | yes |
| 6 and later | 21×17 | 6 | 8 | 3 | 5 | yes |

Every weekly maze allows 1 ping, the same budget as Daily Echo. Hidden traps are placed only when the exit stays reachable.

The backend reads `DATABASE_URL`. Docker Compose sets it to the Postgres service.

## Expo Go

Expo Go opens the existing game. `mobile/` is an Expo SDK 58 app whose only screen is a WebView. The WebView loads the shared frontend from `frontend/`. Gameplay, the player-name gate, and the leaderboard stay in that frontend.

The live API does not allow browser calls from another origin, so the phone must load the game and `/api` from one URL.

```bash
cd frontend && npm run build
cd ../mobile && npm install
API_ORIGIN=http://127.0.0.1:8000 npm run serve-game
```

In another terminal, point Expo at a URL the phone can open. For a phone that cannot reach this machine, publish the game server and pass that URL:

```bash
cd mobile
EXPO_PUBLIC_GAME_URL=https://your-game-host.example npx expo start --tunnel ngrok
```

Scan the QR code with Expo Go for SDK 58. The WebView should show the player-name gate, then the game. `EXPO_PUBLIC_GAME_URL` can also be the existing web game URL when that site already serves both the frontend and `/api`.

## Feedback

After a player enters a name, a **FEEDBACK** button sits at the bottom left of the game screen. Clicking it opens a form where the player can report a bug or another issue and describe what happened.

Each report is stored in Postgres through FastAPI and starts with status `open`.

- `open` — newly submitted, waiting to be handled
- `in_progress` — someone is working on it
- `closed` — the report is finished

Players can submit reports from the game. Status changes go through `PATCH /api/feedback/{id}`. `GET /api/feedback?status=open` lists reports in that status.

A closed ticket can store the code that fixed it. `PATCH /api/feedback/{id}` accepts a `fix` object with `pullRequestUrl`, `mergeCommit`, `featureCommit`, and `changedFiles`. The ticket must already be closed, or the same request must set `status` to `closed`. `GET /api/feedback/{id}` returns that `fix`, or `null` when no code is linked. Linking a fix does not reopen the ticket.

## Original rules

| Action | Touch | Keyboard |
|---|---|---|
| Ping | Tap | Space |
| Move | Drag | Arrow keys / WASD |

1 ping = ★★★, 2 = ★★, more = ★. Walls, creatures, and hidden traps kill on touch.
