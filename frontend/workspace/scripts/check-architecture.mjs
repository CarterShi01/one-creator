import { readdir, readFile, stat } from "node:fs/promises";
import { relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const src = resolve(root, "src");
const desktop = resolve(root, "../client/src");
const web = resolve(root, "../web/src");
const frontendCore = resolve(root, "../frontend-core/src");
const contract = resolve(root, "../contract");

const forbiddenPackages = [
  "@patternfly",
  "react-aria-components",
  "tailwindcss",
  "lucide-react",
  "@ui5/webcomponents",
  "@ui5/webcomponents-react",
];

const forbiddenRootDirectories = ["components", "hooks", "helpers", "utils", "common", "misc"];

async function filesBelow(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const nested = await Promise.all(entries.map(async (entry) => {
    const target = resolve(directory, entry.name);
    return entry.isDirectory() ? filesBelow(target) : [target];
  }));
  return nested.flat();
}

function normalized(path) {
  return relative(root, path).split(sep).join("/");
}

export function importSources(content) {
  const staticSources = [...content.matchAll(
    /^\s*(?:import\s+(?:type\s+)?(?:[^"'`;]*?\s+from\s+)?|export\s+(?:type\s+)?[^"'`;]*?\s+from\s+)["']([^"']+)["']/gm,
  )];
  const dynamicSources = [...content.matchAll(/\bimport\s*\(\s*["']([^"']+)["']\s*\)/g)];
  return [...staticSources, ...dynamicSources].map((match) => match[1]);
}

export function interactionViolations(path, content) {
  const violations = [];
  const primitive = path.startsWith("src/ui/primitives/");
  if (!primitive && importSources(content).some((source) =>
    /(?:^|\/)(?:radix-ui(?:\/|$)|@radix-ui\/|@tanstack\/react-virtual(?:\/|$)|react-resizable-panels(?:\/|$))/.test(source))) {
    violations.push(`${path}: interaction and layout libraries must stay inside ui/primitives`);
  }
  if (/\.tsx$/.test(path) && !primitive
    && (/<dialog\b/.test(content) || /<(?:div|section|aside)\b[^>]*\brole=["'](?:dialog|alertdialog|menu)["']/.test(content)
      || /\b(?:window\.confirm|showModal)\s*\(/.test(content))) {
    violations.push(`${path}: use the shared overlay primitives instead of a handwritten menu or modal`);
  }
  return violations;
}

function dependencyTarget(file, source, graph) {
  let base;
  if (source.startsWith(".")) base = resolve(file, "..", source);
  else if (source.startsWith("@/")) base = resolve(src, source.slice(2));
  else if (source === "@frontend/workspace") base = resolve(src, "index");
  else if (source.startsWith("@frontend/workspace/")) base = resolve(src, source.slice("@frontend/workspace/".length));
  else if (source === "@frontend/frontend-core") base = resolve(frontendCore, "index");
  else if (source.startsWith("@frontend/frontend-core/")) base = resolve(frontendCore, source.slice("@frontend/frontend-core/".length));
  else if (source.startsWith("@oc/contract/")) base = resolve(contract, source.slice("@oc/contract/".length));
  if (!base) return null;
  return [base, `${base}.ts`, `${base}.tsx`, `${base}.css`, `${base}.js`, `${base}.mjs`, `${base}.cjs`,
    base.replace(/\.js$/, ".ts"), base.replace(/\.js$/, ".tsx"),
    resolve(base, "index.ts"), resolve(base, "index.tsx"), resolve(base, "index.js"), resolve(base, "index.mjs")].find((candidate) => graph.has(candidate)) ?? null;
}

export function mobileDependencyViolations(graph) {
  const violations = [];
  const forbidden = (file) => {
    const path = normalized(file);
    if (path === "src/ui/primitives/BrandMark.tsx") return false;
    return /^(?:src\/(?:surfaces|floorplans|app|ui)\/|\.\.\/client\/src\/|\.\.\/web\/src\/app\/)/.test(path);
  };
  for (const entry of graph.keys()) {
    if (!normalized(entry).startsWith("../web/src/mobile-next/")) continue;
    const seen = new Set(), queue = [{ file: entry, chain: [] }];
    while (queue.length) {
      const { file, chain } = queue.shift();
      if (seen.has(file)) continue;
      seen.add(file);
      if (forbidden(file)) {
        violations.push(`${normalized(entry)}: Mobile reaches desktop presentation via ${[...chain, normalized(file)].join(" -> ")}`);
        break;
      }
      if (/\bimport\s*\(\s*(?!["'\s])|import\.meta\.glob/.test(graph.get(file))) {
        violations.push(`${normalized(entry)}: Mobile dependency discovery cannot use a computed module import in ${normalized(file)}`);
        break;
      }
      for (const source of importSources(graph.get(file))) {
        const target = dependencyTarget(file, source, graph);
        if (target) queue.push({ file: target, chain: [...chain, normalized(file)] });
      }
    }
  }
  return violations;
}

async function existsSource(path) {
  for (const extension of ["", ".ts", ".tsx", ".css", "/index.ts", "/index.tsx"]) {
    if (await stat(`${path}${extension}`).then((info) => info.isFile(), () => false)) return true;
  }
  return false;
}

export async function architectureViolations({ includeWeb = true } = {}) {
  const violations = [];
  const directories = [src, desktop, ...(includeWeb ? [web] : [])];
  const presentDirectories = [];
  for (const directory of directories) {
    if (!await stat(directory).then((info) => info.isDirectory(), () => false)) continue;
    presentDirectories.push(directory);
    const topEntries = await readdir(directory, { withFileTypes: true });
    for (const name of forbiddenRootDirectories) {
      if (topEntries.some((entry) => entry.isDirectory() && entry.name === name)) {
        violations.push(`${normalized(directory)}/${name}/ is an unowned root dumping-ground directory`);
      }
    }
  }

  const packages = ["workspace", "client", ...(includeWeb ? ["web"] : [])];
  for (const name of packages) {
    if (!await stat(resolve(root, `../${name}/package.json`)).then((info) => info.isFile(), () => false)) continue;
    const manifest = JSON.parse(await readFile(resolve(root, `../${name}/package.json`), "utf8"));
    for (const [dependency, location] of Object.entries(manifest.dependencies ?? {})) {
      if (dependency.startsWith("@patternfly/")) violations.push(`${name}/package.json: retired PatternFly dependency ${dependency}`);
      if ((name !== "web" && /(?:@frontend\/web\b|file:\.\.\/web\b)/.test(`${dependency} ${location}`))
          || (name === "workspace" && /(?:@frontend\/client|file:.*client)/.test(`${dependency} ${location}`))) {
        violations.push(`${name}/package.json: forbidden platform dependency ${dependency}`);
      }
    }
  }

  const files = (await Promise.all([...presentDirectories, frontendCore, contract].map(filesBelow))).flat()
    .filter((path) => /\.(?:ts|tsx|css|js|mjs|cjs)$/.test(path));
  const sourceGraph = new Map();
  for (const file of files) {
    const path = normalized(file);
    const logicalPath = path.replace(/^\.\.\/(?:client|web)\//, "");
    const shared = path.startsWith("src/");
    const desktopSource = path.startsWith("../client/");
    const content = await readFile(file, "utf8");
    sourceGraph.set(file, content);
    const sources = importSources(content);
    violations.push(...interactionViolations(path, content));

    for (const source of sources) {
      if (shared && /^@frontend\/(?:client|web)(?:\/|$)/.test(source)) {
        violations.push(`${path}: shared kernel imports a platform entry`);
      }
      if ((shared || desktopSource) && /^@frontend\/web(?:\/|$)|(?:^|\/)web\/(?:src|ui-contract)\//.test(source)) {
        violations.push(`${path}: Desktop or shared kernel imports Web source/runtime`);
      }
      if (source.startsWith("@/") && !await existsSource(resolve(src, source.slice(2)))) {
        violations.push(`${path}: @/ must resolve to an existing shared kernel module: ${source}`);
      }
      if (shared && source.startsWith(".")) {
        const target = normalized(resolve(file, "..", source));
        if (!target.startsWith("src/")) violations.push(`${path}: relative import escapes the shared kernel: ${source}`);
      }
    }

    if (path.startsWith("../frontend-core/")) {
      if (/\.(?:tsx|css)$/.test(path)) violations.push(`${path}: frontend-core must be pure TypeScript`);
      if (sources.some((source) => !source.startsWith("."))) {
        violations.push(`${path}: frontend-core may only import its own relative pure modules`);
      }
      if (/\b(?:window|document|navigator|localStorage|sessionStorage|HTMLElement)\b/.test(content)) {
        violations.push(`${path}: frontend-core depends on a browser global`);
      }
    }

    for (const dependency of forbiddenPackages) {
      if (sources.some((source) => source === dependency || source.startsWith(`${dependency}/`))) {
        violations.push(`${path}: forbidden dependency ${dependency}`);
      }
    }

    if (sources.some((source) => /(?:^|\/)web(?:\/src)?(?:\/|$)/.test(source) || source.includes("cockpit/web"))) {
      violations.push(`${path}: imports Legacy web code`);
    }

    if (logicalPath.startsWith("src/surfaces/") && path.endsWith(".css") && /\.oc-floorplan(?:\b|__|\[|:)/.test(content)) {
      violations.push(`${path}: Surface CSS may not override the shared Floorplan envelope`);
    }

    if (logicalPath.startsWith("src/state/") && /\.store\.(?:ts|tsx)$/.test(path)
        && sources.some((source) => source.startsWith("@tanstack/") || source.includes("/query") || source.includes("/routing"))) {
      violations.push(`${path}: Zustand store mirrors Query or URL ownership`);
    }

    if (logicalPath.startsWith("src/floorplans/") || logicalPath.startsWith("src/ui/") || logicalPath.startsWith("src/query/")
        || logicalPath.startsWith("src/routing/") || logicalPath.startsWith("src/state/") || logicalPath.startsWith("src/platform/")) {
      if (sources.some((source) => source.startsWith("@/surfaces/"))) {
        violations.push(`${path}: lower layer imports a business Surface`);
      }
    }
  }

  if (includeWeb) violations.push(...mobileDependencyViolations(sourceGraph));
  return violations;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const violations = await architectureViolations({ includeWeb: !process.argv.includes("--desktop") });
  if (violations.length) {
    process.stderr.write(`${violations.map((item) => `✗ ${item}`).join("\n")}\n`);
    process.exitCode = 1;
  } else {
    process.stdout.write("✓ Cockpit client-first architecture boundary passed\n");
  }
}
