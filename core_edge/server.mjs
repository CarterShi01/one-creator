import http from "node:http";
import { upstreamFor } from "./routes.mjs";

const HOP = new Set([
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
  "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length",
]);

function headersOf(source) {
  const headers = {};
  for (const [name, value] of Object.entries(source)) {
    if (!HOP.has(name.toLowerCase()) && value !== undefined) headers[name] = value;
  }
  return headers;
}

const server = http.createServer((req, res) => {
  const path = req.url || "/";
  if (path.split("?", 1)[0] === "/health") {
    res.writeHead(200, { "content-type": "text/plain", "content-length": "3" });
    res.end("ok\n");
    return;
  }
  const base = upstreamFor(path);
  if (!base) {
    res.writeHead(404, { "content-type": "application/json" });
    res.end('{"error":"not found"}');
    return;
  }
  const target = new URL(base);
  const upstream = http.request({
    protocol: target.protocol,
    hostname: target.hostname,
    port: target.port,
    method: req.method,
    path,
    headers: headersOf(req.headers),
    timeout: Number(process.env.OC_EDGE_TIMEOUT_MS || 120_000),
  }, (incoming) => {
    res.writeHead(incoming.statusCode || 502, headersOf(incoming.headers));
    incoming.pipe(res);
  });
  upstream.on("timeout", () => upstream.destroy(new Error("timeout")));
  upstream.on("error", () => {
    if (!res.headersSent) res.writeHead(502, { "content-type": "application/json" });
    if (!res.writableEnded) res.end('{"error":"upstream unavailable"}');
  });
  req.on("aborted", () => upstream.destroy());
  req.pipe(upstream);
});

server.listen(
  Number(process.env.OC_EDGE_PORT || 8932),
  process.env.OC_EDGE_HOST || "0.0.0.0",
  () => console.log("OC private edge ready"),
);
