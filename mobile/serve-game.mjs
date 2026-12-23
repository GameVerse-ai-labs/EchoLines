/**
 * Serve the shared frontend build and proxy /api to the existing Echo Lines API.
 * The phone WebView needs one origin, because the live API does not send CORS headers.
 */
import { createReadStream, existsSync, statSync } from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../frontend/dist");
const apiOrigin = (process.env.API_ORIGIN || "http://127.0.0.1:8000").replace(/\/$/, "");
const port = Number(process.env.PORT || 8090);

const types = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".map": "application/json; charset=utf-8",
  ".mp4": "video/mp4",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
};

function send(res, status, body, type = "text/plain; charset=utf-8") {
  res.writeHead(status, { "content-type": type });
  res.end(body);
}

async function proxyApi(req, res) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const body = Buffer.concat(chunks);
  const headers = { ...req.headers };
  delete headers.host;
  delete headers.connection;
  delete headers["content-length"];
  const upstream = await fetch(apiOrigin + req.url, {
    method: req.method,
    headers,
    body: req.method === "GET" || req.method === "HEAD" ? undefined : body,
  });
  const payload = Buffer.from(await upstream.arrayBuffer());
  const out = {};
  upstream.headers.forEach((value, key) => {
    if (key === "content-encoding" || key === "transfer-encoding" || key === "content-length") return;
    out[key] = value;
  });
  res.writeHead(upstream.status, out);
  res.end(payload);
}

function fileFor(urlPath) {
  let clean = decodeURIComponent(urlPath.split("?")[0] || "/");
  if (clean === "/") clean = "/index.html";
  if (clean === "/tools") clean = "/tools.html";
  const file = path.normalize(path.join(root, clean));
  if (!file.startsWith(root)) return null;
  return file;
}

if (!existsSync(path.join(root, "index.html"))) {
  console.error("Build the shared frontend first: cd frontend && npm run build");
  process.exit(1);
}

const server = http.createServer((req, res) => {
  if (!req.url) {
    send(res, 400, "Bad request");
    return;
  }
  if (req.url.startsWith("/api/")) {
    proxyApi(req, res).catch((error) => {
      send(res, 502, error instanceof Error ? error.message : "API unavailable");
    });
    return;
  }
  const file = fileFor(req.url);
  if (!file || !existsSync(file) || !statSync(file).isFile()) {
    send(res, 404, "Not found");
    return;
  }
  res.writeHead(200, { "content-type": types[path.extname(file)] || "application/octet-stream" });
  createReadStream(file).pipe(res);
});

server.listen(port, "0.0.0.0", () => {
  console.log(`Echo Lines game for Expo Go: http://127.0.0.1:${port}`);
  console.log(`API proxy: ${apiOrigin}`);
});
