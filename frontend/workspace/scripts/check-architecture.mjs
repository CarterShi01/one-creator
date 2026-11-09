import { readdir, readFile, stat } from "node:fs/promises";
import { relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const src = resolve(root, "src");
const desktop = resolve(root, "../client/src");
const web = resolve(root, "../web/src");
const frontendCore = resolve(root, "../frontend-core/src");

const forbiddenPackages = [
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

function importSources(content) {
  return [...content.matchAll(/(?:from\s+|import\s*\(?\s*)["']([^"']+)["']/g)].map((match) => match[1]);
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
      if ((name !== "web" && /(?:@frontend\/web\b|file:\.\.\/web\b)/.test(`${dependency} ${location}`))
          || (name === "workspace" && /(?:@frontend\/client|file:.*client)/.test(`${dependency} ${location}`))) {
        violations.push(`${name}/package.json: forbidden platform dependency ${dependency}`);
      }
    }
  }

  const files = (await Promise.all([...presentDirectories, frontendCore].map(filesBelow))).flat()
    .filter((path) => /\.(?:ts|tsx|css)$/.test(path));
  for (const file of files) {
    const path = normalized(file);
    const logicalPath = path.replace(/^\.\.\/(?:client|web)\//, "");
    const shared = path.startsWith("src/");
    const desktopSource = path.startsWith("../client/");
    const content = await readFile(file, "utf8");
    const sources = importSources(content);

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

    if (!path.endsWith(".css") && sources.some((source) => source.startsWith("@patternfly/react-"))
        && !logicalPath.startsWith("src/ui/enterprise/") && !logicalPath.startsWith("src/floorplans/")) {
      violations.push(`${path}: PatternFly React imports are only allowed in src/ui/enterprise or src/floorplans`);
    }

    if (logicalPath.startsWith("src/surfaces/") && sources.some((source) => source.startsWith("@patternfly/"))) {
      violations.push(`${path}: Surface bypasses the Cockpit UI boundary`);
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
