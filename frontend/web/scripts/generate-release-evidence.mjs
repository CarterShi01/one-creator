import { readFile, readdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const packageDocument = JSON.parse(await readFile(resolve(root, "package.json"), "utf8"));
const lock = JSON.parse(await readFile(resolve(root, "package-lock.json"), "utf8"));
const bundleBudget = JSON.parse(await readFile(resolve(root, "bundle-budget.json"), "utf8"));

const components = new Map();
for (const [path, value] of Object.entries(lock.packages)) {
  if (!path.startsWith("node_modules/") || value.dev === true || !value.version) continue;
  const name = path.slice(path.lastIndexOf("node_modules/") + "node_modules/".length);
  const key = `${name}@${value.version}`;
  components.set(key, {
    type: "library",
    "bom-ref": `pkg:npm/${encodeURIComponent(name)}@${value.version}`,
    name,
    version: value.version,
    licenses: [{ license: { name: value.license ?? "UNKNOWN" } }],
    purl: `pkg:npm/${encodeURIComponent(name)}@${value.version}`,
    ...(value.integrity?.startsWith("sha512-") ? { hashes: [{ alg: "SHA-512", content: Buffer.from(value.integrity.slice("sha512-".length), "base64").toString("hex") }] } : {}),
  });
}
const sorted = [...components.values()].sort((left, right) => left.name.localeCompare(right.name) || left.version.localeCompare(right.version));
const unknown = sorted.filter((component) => component.licenses[0].license.name === "UNKNOWN");
if (unknown.length) throw new Error(`missing license metadata: ${unknown.map((component) => component.name).join(", ")}`);

const generatedAt = new Date().toISOString();
const sbom = {
  bomFormat: "CycloneDX",
  specVersion: "1.5",
  serialNumber: `urn:uuid:${crypto.randomUUID()}`,
  version: 1,
  metadata: {
    timestamp: generatedAt,
    component: { type: "application", name: packageDocument.name, version: packageDocument.version },
    tools: { components: [{ type: "application", name: "Cockpit Next release evidence generator", version: "1" }] },
  },
  components: sorted,
};

const licenses = new Map();
for (const component of sorted) {
  const license = component.licenses[0].license.name;
  const entries = licenses.get(license) ?? [];
  entries.push(`${component.name}@${component.version}`);
  licenses.set(license, entries);
}
const notice = [
  "# Cockpit Next third-party notices",
  "",
  `Generated ${generatedAt}. This inventory covers the production dependency closure in package-lock.json; development-only packages are excluded. The authoritative license text remains in each distributed package and upstream project.`,
  "",
  ...[...licenses.entries()].sort(([left], [right]) => left.localeCompare(right)).flatMap(([license, entries]) => [
    `## ${license}`,
    "",
    ...entries.sort().map((entry) => `- ${entry}`),
    "",
  ]),
];

async function filesBelow(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  return (await Promise.all(entries.map((entry) => entry.isDirectory()
    ? filesBelow(resolve(directory, entry.name))
    : [resolve(directory, entry.name)]))).flat();
}
const dist = resolve(root, "dist");
const privateWeb = JSON.parse(await readFile(resolve(dist, "private-web-bundle-evidence.json"), "utf8"));
if (privateWeb.schema !== "oc.private-web-bundle/1"
  || !Array.isArray(privateWeb.forbidden_desktop_or_graph_modules)
  || privateWeb.forbidden_desktop_or_graph_modules.length) {
  throw new Error("release evidence requires a verified light-only private Web build");
}
const bundleRows = [];
for (const path of (await filesBelow(dist)).filter((item) => /\.(?:js|css)$/.test(item))) {
  const bytes = await readFile(path);
  bundleRows.push({ file: path.slice(dist.length + 1), bytes: bytes.byteLength, gzip_bytes: gzipSync(bytes).byteLength });
}
bundleRows.sort((left, right) => right.bytes - left.bytes);
const totals = bundleRows.reduce((result, row) => ({ bytes: result.bytes + row.bytes, gzip_bytes: result.gzip_bytes + row.gzip_bytes }), { bytes: 0, gzip_bytes: 0 });
const performance = {
  schema_version: 1,
  generated_at: generatedAt,
  budget_revision: "v2.6.0",
  budgets: { max_minified_chunk_bytes: 500_000, total_js_css_gzip_bytes: bundleBudget.total_gzip_bytes, route_dom_interactive_ms: 10_000, js_heap_bytes: 268_435_456 },
  totals,
  largest_chunk: bundleRows[0],
  over_budget_chunks: bundleRows.filter((row) => row.bytes > 500_000),
  route_isolation: {
    cytoscape: "absent from private Web application JS; desktop graphs belong to the shared workspace",
    source: "dist/private-web-bundle-evidence.json",
    rendered_module_count: privateWeb.rendered_module_count,
    forbidden_desktop_or_graph_modules: privateWeb.forbidden_desktop_or_graph_modules,
  },
  files: bundleRows,
};
if (performance.over_budget_chunks.length || totals.gzip_bytes > performance.budgets.total_js_css_gzip_bytes) {
  throw new Error("release bundle exceeds the current Cockpit Next budget");
}
await writeFile(resolve(root, "migration/sbom.cdx.json"), `${JSON.stringify(sbom, null, 2)}\n`);
await writeFile(resolve(root, "migration/third-party-notices.md"), `${notice.join("\n").trim()}\n`);
await writeFile(resolve(root, "migration/m12-performance.json"), `${JSON.stringify(performance, null, 2)}\n`);
process.stdout.write(`✓ release evidence: CycloneDX SBOM/notices for ${sorted.length} production packages; bundle ${totals.gzip_bytes} gzip bytes\n`);
