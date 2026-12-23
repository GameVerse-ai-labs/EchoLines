export type GameState = "menu" | "levels" | "play" | "dead" | "win";

export interface World {
  name: string;
  hue: number;
}

export interface LevelDef {
  name: string;
  w: number;
  pings: number;
  grid: string[];
  mirror?: boolean;
  daily?: boolean;
  weekly?: boolean;
}

export interface PlayerCosmetics {
  color: string;
  shape: string;
  owned: string[];
}

export interface ShopItem {
  id: string;
  slot: "color" | "shape";
  name: string;
  cost: number;
  hue: number | null;
}

export interface PlayerRecord {
  id: string;
  name: string;
  stars: Record<string, number>;
  daily: Record<string, number>;
  weekly: Record<string, number>;
  totalStars: number;
  dailyStars: number;
  weeklyStars: number;
  echoes: number;
  listed?: boolean;
  cosmetics: PlayerCosmetics;
  echoesAwarded?: number;
  created?: boolean;
}

export interface LeaderboardRow {
  id: string;
  name: string;
  totalStars: number;
  dailyStars: number;
  weeklyStars: number;
  completionSeconds: number | null;
  rank: number;
}

export interface ScorePayload {
  kind: "campaign" | "daily" | "weekly";
  stars: number;
  level?: number;
  day?: string;
  week?: string;
  pingsUsed?: number;
  timeSeconds?: number;
}

export type FeedbackKind = "bug" | "issue";
export type FeedbackStatus = "open" | "in_progress" | "closed";

export interface FeedbackFix {
  pullRequestUrl: string;
  mergeCommit: string;
  featureCommit: string;
  changedFiles: string[];
}

export interface FeedbackReport {
  id: string;
  playerId: string;
  playerName: string;
  kind: FeedbackKind;
  message: string;
  status: FeedbackStatus;
  createdAt: string;
  updatedAt: string;
  fix: FeedbackFix | null;
}

export interface ProgressStore {
  stars: Record<string, number>;
  daily: Record<string, number>;
  weekly: Record<string, number>;
}

interface ClaudeHot {
  snapshot?: (fn: () => unknown) => void;
  ready?: (fn: (data: { lvl?: string | number }) => void) => void;
  data?: { lvl?: string | number };
}

declare global {
  interface Window {
    claude?: { hot?: ClaudeHot };
    webkitAudioContext?: typeof AudioContext;
  }
  interface Navigator {
    audioSession?: { type: string };
  }
}

export {};
