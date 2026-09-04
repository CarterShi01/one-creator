import { readdir, readFile } from "node:fs/promises";
import { relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const src = resolve(root, "src");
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
  return [...content.matchAll(/(?:from\s+|import\s*\()\s*["']([^"']+)["']/g)].map((match) => match[1]);
}

export async function architectureViolations() {
  const violations = [];
  const topEntries = await readdir(src, { withFileTypes: true });
  for (const name of forbiddenRootDirectories) {
    if (topEntries.some((entry) => entry.isDirectory() && entry.name === name)) {
      violations.push(`src/${name}/ is an unowned root dumping-ground directory`);
    }
  }

  const files = [...await filesBelow(src), ...await filesBelow(frontendCore)]
    .filter((path) => /\.(?:ts|tsx|css)$/.test(path));
  for (const file of files) {
    const path = normalized(file);
    const content = await readFile(file, "utf8");
    const sources = importSources(content);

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

    if (sources.some((source) => source.startsWith("@patternfly/react-"))
        && !path.startsWith("src/ui/enterprise/") && !path.startsWith("src/floorplans/")) {
      violations.push(`${path}: PatternFly React imports are only allowed in src/ui/enterprise or src/floorplans`);
    }

    if (path.startsWith("src/surfaces/") && sources.some((source) => source.startsWith("@patternfly/"))) {
      violations.push(`${path}: Surface bypasses the Cockpit UI boundary`);
    }

    if (path.startsWith("src/surfaces/") && path.endsWith(".css") && /\.oc-floorplan(?:\b|__|\[|:)/.test(content)) {
      violations.push(`${path}: Surface CSS may not override the shared Floorplan envelope`);
    }

    if (path.startsWith("src/state/") && /\.store\.(?:ts|tsx)$/.test(path)
        && sources.some((source) => source.startsWith("@tanstack/") || source.includes("/query") || source.includes("/routing"))) {
      violations.push(`${path}: Zustand store mirrors Query or URL ownership`);
    }

    if (path.startsWith("src/floorplans/") || path.startsWith("src/ui/") || path.startsWith("src/query/")
        || path.startsWith("src/routing/") || path.startsWith("src/state/") || path.startsWith("src/platform/")) {
      if (sources.some((source) => source.startsWith("@/surfaces/"))) {
        violations.push(`${path}: lower layer imports a business Surface`);
      }
    }
  }

  return violations;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const violations = await architectureViolations();
  if (violations.length) {
    process.stderr.write(`${violations.map((item) => `✗ ${item}`).join("\n")}\n`);
    process.exitCode = 1;
  } else {
    process.stdout.write("✓ Cockpit Next architecture boundary passed\n");
  }
}
