import type { LevelDef } from "./types";

export interface WeeklyDifficulty {
  tier: number;
  width: number;
  height: number;
  creatures: number;
  pings: number;
  shifting: number;
  fake: number;
  voids: number;
  mirror: boolean;
}

const EPOCH_MONDAY = new Date(2026, 11, 21);

function mulberry32(seed: number): () => number {
  let a = seed | 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function localDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function mondayOf(date: Date): Date {
  const day = localDay(date);
  const weekday = (day.getDay() + 6) % 7;
  day.setDate(day.getDate() - weekday);
  return day;
}

export function isoWeekKey(date = new Date()): string {
  const thursday = localDay(date);
  const weekday = (thursday.getDay() + 6) % 7;
  thursday.setDate(thursday.getDate() - weekday + 3);
  const isoYear = thursday.getFullYear();
  const week1 = new Date(isoYear, 0, 4);
  const week1Weekday = (week1.getDay() + 6) % 7;
  week1.setDate(week1.getDate() - week1Weekday + 3);
  const week = 1 + Math.round((thursday.getTime() - week1.getTime()) / 604800000);
  return isoYear + "-W" + String(week).padStart(2, "0");
}

export function weeklyTier(date = new Date()): number {
  const weeks = Math.round(
    (mondayOf(date).getTime() - mondayOf(EPOCH_MONDAY).getTime()) / 604800000,
  );
  return Math.max(0, weeks);
}

export function weeklyDifficulty(tier: number): WeeklyDifficulty {
  const safe = Math.max(0, Math.floor(tier));
  const capped = Math.min(safe, 6);
  return {
    tier: safe,
    width: capped < 2 ? 15 : capped < 4 ? 17 : capped < 6 ? 19 : 21,
    height: capped < 2 ? 13 : capped < 5 ? 15 : 17,
    creatures: Math.min(6, 3 + Math.floor(capped / 2)),
    pings: 1,
    shifting: Math.min(8, 2 + capped),
    fake: capped < 1 ? 0 : Math.min(4, 1 + Math.floor((capped - 1) / 2)),
    voids: capped < 2 ? 0 : Math.min(5, capped - 1),
    mirror: capped >= 4,
  };
}

function seedFrom(key: string): number {
  let seed = 0;
  for (const ch of key) seed = (seed * 31 + ch.charCodeAt(0)) | 0;
  return seed;
}

function carveMaze(width: number, height: number, rnd: () => number): string[][] {
  const grid = Array.from({ length: height }, () => Array(width).fill("#"));
  const stack: [number, number][] = [[1, 1]];
  grid[1][1] = ".";
  while (stack.length) {
    const [r, c] = stack[stack.length - 1];
    const dirs: [number, number][] = [
      [0, 2],
      [0, -2],
      [2, 0],
      [-2, 0],
    ];
    for (let i = dirs.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      [dirs[i], dirs[j]] = [dirs[j], dirs[i]];
    }
    let moved = false;
    for (const [dr, dc] of dirs) {
      const nr = r + dr;
      const nc = c + dc;
      if (nr > 0 && nr < height - 1 && nc > 0 && nc < width - 1 && grid[nr][nc] === "#") {
        grid[nr][nc] = ".";
        grid[r + dr / 2][c + dc / 2] = ".";
        stack.push([nr, nc]);
        moved = true;
        break;
      }
    }
    if (!moved) stack.pop();
  }
  grid[1][1] = "S";
  grid[height - 2][width - 2] = "E";
  return grid;
}

function exitReachable(grid: string[][]): boolean {
  const height = grid.length;
  const width = grid[0].length;
  const seen = new Set<string>(["1,1"]);
  const queue: [number, number][] = [[1, 1]];
  while (queue.length) {
    const [r, c] = queue.pop() as [number, number];
    if (grid[r][c] === "E") return true;
    for (const [dr, dc] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ] as [number, number][]) {
      const nr = r + dr;
      const nc = c + dc;
      if (nr < 0 || nc < 0 || nr >= height || nc >= width) continue;
      const ch = grid[nr][nc];
      if (ch === "#" || ch === "D") continue;
      const key = nr + "," + nc;
      if (seen.has(key)) continue;
      seen.add(key);
      queue.push([nr, nc]);
    }
  }
  return false;
}

function floorCells(grid: string[][], minDistance: number): [number, number][] {
  const cells: [number, number][] = [];
  for (let r = 1; r < grid.length - 1; r++) {
    for (let c = 1; c < grid[0].length - 1; c++) {
      if (grid[r][c] === "." && r + c > minDistance) cells.push([r, c]);
    }
  }
  return cells;
}

function place(
  grid: string[][],
  cells: [number, number][],
  count: number,
  mark: string,
  rnd: () => number,
  mustStayOpen: boolean,
): void {
  let placed = 0;
  while (placed < count && cells.length) {
    const index = Math.floor(rnd() * cells.length);
    const [r, c] = cells.splice(index, 1)[0];
    if (grid[r][c] !== ".") continue;
    grid[r][c] = mark;
    if (mustStayOpen && !exitReachable(grid)) {
      grid[r][c] = ".";
      continue;
    }
    placed++;
  }
}

export function genWeekly(date = new Date()): LevelDef {
  const key = isoWeekKey(date);
  const difficulty = weeklyDifficulty(weeklyTier(date));
  const rnd = mulberry32(seedFrom(key));
  const grid = carveMaze(difficulty.width, difficulty.height, rnd);
  const cells = floorCells(grid, 8);
  place(grid, cells, difficulty.creatures, "H", rnd, false);
  place(grid, cells, difficulty.shifting, "X", rnd, false);
  place(grid, cells, difficulty.fake, "L", rnd, false);
  place(grid, cells, difficulty.voids, "D", rnd, true);
  return {
    name: "Weekly Echo · " + key + " · tier " + difficulty.tier,
    w: Math.floor(rnd() * 5),
    pings: difficulty.pings,
    weekly: true,
    mirror: difficulty.mirror,
    grid: grid.map((row) => row.join("")),
  };
}
