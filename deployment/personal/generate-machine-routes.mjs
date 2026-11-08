/** Render the Personal edge from the existing canonical machine-gateway projection. */
import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

export function machineSurface(source) {
  const rows = [...source.matchAll(/^\s*(\{"path":.+\}),?\s*$/gm)].map((match) => JSON.parse(match[1]));
  if (!rows.length) throw new Error("Machine gateway projection is empty");
  const seen = new Set();
  for (const row of rows) {
    if (Object.keys(row).sort().join(",") !== "auth,match,path"
        || !/^\/[A-Za-z0-9._/-]+$/.test(row.path) || row.path.includes("..")
        || !["exact", "prefix"].includes(row.match)
        || !["anonymous", "bearer"].includes(row.auth)
        || (row.match === "prefix" && !row.path.endsWith("/"))
        || seen.has(row.path)) throw new Error("Invalid canonical machine route");
    seen.add(row.path);
  }
  // Personal already serves the shared browser setup page and MCP transport,
  // and the Edge forwards all of /v1 (the OC App human API, which accepts the
  // browser session cookie as well as Bearer tokens) through one location.
  return rows.filter((row) => row.path !== "/setup" && row.path !== "/mcp"
    && row.path !== "/v1" && !row.path.startsWith("/v1/"));
}

// Machine routes that a person reaches in the browser with their OC session
// (MCP OAuth consent). They keep the cookie and public Host; every other
// machine route strips browser cookies.
export const BROWSER_SESSION_MACHINE_PATHS = new Set(["/oauth/authorize"]);

export function renderMachineRoutes(source) {
  const locations = machineSurface(source);
  if (!locations.some((row) => row.path === "/health/live")) {
    locations.unshift({ path: "/health/live", match: "exact", auth: "anonymous" });
  }
  return [
    "# Generated from deployment/personal/public-surface.generated.ts; upstream retains authentication.",
    ...locations.map((row) => [
      `location ${row.match === "exact" ? "=" : "^~"} ${row.path} {`,
      ...(row.auth === "bearer"
        ? ['    if ($http_authorization !~* "^Bearer [^[:space:]]+$") { return 401; }'] : []),
      BROWSER_SESSION_MACHINE_PATHS.has(row.path)
        ? "    include /etc/nginx/oc-app-human-proxy.conf;"
        : "    include /etc/nginx/oc-app-proxy.conf;",
      "    proxy_read_timeout 60s;",
      "    proxy_send_timeout 60s;",
      "}",
    ].join("\n")),
    "location = /bundle { return 404; }",
    "",
  ].join("\n\n");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  if (args.length !== 4 || args[0] !== "--surface" || args[2] !== "--output") {
    throw new Error("Expected --surface <canonical projection> --output <nginx include>");
  }
  await writeFile(args[3], renderMachineRoutes(await readFile(args[1], "utf8")), "utf8");
}
