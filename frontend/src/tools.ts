import { api, escapeHtml } from "./api";
import type { LeaderboardRow } from "./types";

const healthStatus = document.getElementById("healthStatus");
const toolsBoard = document.getElementById("toolsBoard");
const toolsEmpty = document.getElementById("toolsEmpty");
const refreshTools = document.getElementById("refreshTools");

async function loadTools(): Promise<void> {
  if (!healthStatus || !toolsBoard || !toolsEmpty) return;
  toolsBoard.innerHTML = "";
  toolsEmpty.hidden = true;
  try {
    const health = await api<{ ok: boolean; database: string }>("/api/health");
    healthStatus.textContent = health.ok
      ? `Backend healthy · ${health.database}`
      : "Backend unhealthy";
    healthStatus.style.color = health.ok ? "#8f8" : "#f88";
  } catch (error) {
    healthStatus.textContent = error instanceof Error ? error.message : "Backend unavailable";
    healthStatus.style.color = "#f88";
  }

  try {
    const data = await api<{ players: LeaderboardRow[] }>("/api/leaderboard");
    const rows = data.players ?? [];
    if (!rows.length) {
      toolsEmpty.hidden = false;
      toolsEmpty.textContent = "No players yet.";
      return;
    }
    for (const row of rows) {
      const li = document.createElement("li");
      li.innerHTML =
        `<span><span class="rank">${row.rank}</span> ${escapeHtml(row.name)}</span>` +
        `<span>${row.completionSeconds == null ? "no time" : row.completionSeconds.toFixed(1) + "s"} · ★ ${row.totalStars}</span>`;
      toolsBoard.appendChild(li);
    }
  } catch (error) {
    toolsEmpty.hidden = false;
    toolsEmpty.textContent = error instanceof Error ? error.message : "Leaderboard unavailable.";
  }
}

refreshTools?.addEventListener("click", () => {
  void loadTools();
});

void loadTools();
