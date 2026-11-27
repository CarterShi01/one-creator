import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { readFile, readdir } from "node:fs/promises";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import ts from "typescript";

const root = fileURLToPath(new URL("..", import.meta.url));
const sourceRoot = join(root, "src");

async function sourceFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  return (await Promise.all(entries.map((entry) => entry.isDirectory()
    ? sourceFiles(join(directory, entry.name))
    : /\.(?:tsx?|jsx?|css)$/.test(entry.name) ? [join(directory, entry.name)] : []))).flat();
}

function importsOf(text, path) {
  const specifiers = [];
  function visit(node) {
    const value = ts.isImportDeclaration(node) || ts.isExportDeclaration(node) ? node.moduleSpecifier
      : ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword ? node.arguments[0] : undefined;
    if (value && ts.isStringLiteralLike(value)) specifiers.push(value.text);
    ts.forEachChild(node, visit);
  }
  visit(ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true));
  return specifiers;
}

test("every private Web source belongs to the real HTML entry or the separately built service worker", async () => {
  const files = await sourceFiles(sourceRoot);
  const modules = new Set(files);
  const edges = new Map();
  for (const file of files) {
    const imports = file.endsWith(".css") ? [] : importsOf(await readFile(file, "utf8"), file);
    for (const specifier of imports) {
      assert.doesNotMatch(specifier,
        /^(?:@frontend\/workspace$|@\/(?:surfaces|floorplans)(?:\/|$)|@\/app\/workspace\/(?:WorkspaceApplication|SurfaceWorkspace)$|cytoscape(?:-dagre)?(?:\/|$))/,
        `${relative(root, file)} must not reconnect the retired full Web application`);
    }
    edges.set(file, imports.filter((specifier) => specifier.startsWith(".")).map((specifier) => {
      const base = resolve(dirname(file), specifier);
      const target = [base, ...[".ts", ".tsx", ".js", ".css"].map((extension) => base + extension),
        ...["index.ts", "index.tsx", "index.js"].map((name) => join(base, name))]
        .find((candidate) => modules.has(candidate));
      assert.ok(target, `${relative(root, file)}: unresolved local import ${specifier}`);
      return target;
    }));
  }
  const html = await readFile(join(root, "index.html"), "utf8");
  const entries = [...html.matchAll(/<script\b[^>]*\bsrc="\/([^"]+)"[^>]*>/g)].map((match) => join(root, match[1]));
  assert.ok(entries.length, "the deployed HTML must declare its module entry");
  // The PWA worker is built independently, not imported into the application JS.
  entries.push(join(sourceRoot, "pwa", "sw.js"));
  const reached = new Set();
  function visit(file) {
    if (reached.has(file)) return;
    assert.ok(modules.has(file), `missing Web root ${relative(root, file)}`);
    reached.add(file);
    for (const dependency of edges.get(file) ?? []) visit(dependency);
  }
  entries.forEach(visit);
  assert.deepEqual(files.filter((file) => !reached.has(file)).map((file) => relative(root, file)), [],
    "delete unreachable Web sources instead of keeping a second application as reference");
});

test("Web declares only its own runtime imports while the desktop graph dependencies retain their shared owner", async () => {
  const web = JSON.parse(await readFile(join(root, "package.json"), "utf8"));
  const workspace = JSON.parse(await readFile(join(root, "..", "workspace", "package.json"), "utf8"));
  for (const name of ["cytoscape", "cytoscape-dagre", "@types/cytoscape", "zustand"]) {
    assert.equal(web.dependencies?.[name] ?? web.devDependencies?.[name], undefined, `${name} is not a Web-owned direct dependency`);
    assert.ok(workspace.dependencies?.[name] ?? workspace.devDependencies?.[name], `${name} retains its real shared owner`);
  }
  for (const path of ["app/shell/CockpitNextApplication.tsx", "app/chrome/SystemTopBar.tsx",
    "app/chrome/system-top-bar.css", "app/index.ts", "test/index.ts"]) {
    assert.equal(existsSync(join(sourceRoot, path)), false, `${path} must not remain as a dormant Web entry`);
  }
});
