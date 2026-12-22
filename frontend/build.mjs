import { cpSync, mkdirSync, rmSync } from "node:fs";
import { build } from "esbuild";

rmSync("dist", { recursive: true, force: true });
mkdirSync("dist", { recursive: true });

await build({
  entryPoints: ["src/game.ts", "src/tools.ts"],
  bundle: true,
  format: "esm",
  target: "es2022",
  outdir: "dist",
  sourcemap: true,
});

cpSync("index.html", "dist/index.html");
cpSync("tools.html", "dist/tools.html");
cpSync("src/styles.css", "dist/styles.css");
cpSync("../media", "dist/media", { recursive: true });
