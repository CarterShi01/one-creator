import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { constants, createReadStream } from "node:fs";
import { copyFile, lstat, mkdir, mkdtemp, readFile, realpath, rm, stat, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { validateReleaseDescriptor } from "../src/release-contract.js";

const root = fileURLToPath(new URL("../", import.meta.url));
const desktopRequire = createRequire(new URL("../../../frontend/client/host/package.json", import.meta.url));
const defaultHosts = ["contextoctopus.com", "www.contextoctopus.com", "oc.enjoyapier.cloud"];

export function publicOrigin(value, allowedHosts = defaultHosts) {
  assert(value, "Set OC_PUBLIC_ORIGIN to the HTTPS website origin under test.");
  const url = new URL(value);
  assert.equal(url.protocol, "https:", "Public acquisition must start at HTTPS.");
  assert.equal(url.username, "", "Public acquisition origins cannot contain credentials.");
  assert.equal(url.password, "", "Public acquisition origins cannot contain credentials.");
  assert.equal(url.pathname, "/", "Supply an origin, not an application path.");
  assert.equal(url.search, "", "Public acquisition origins cannot contain a query.");
  assert.equal(url.hash, "", "Public acquisition origins cannot contain a fragment.");
  assert(allowedHosts.includes(url.hostname), `Public acquisition host is not approved: ${url.hostname}`);
  return url.origin;
}

export function targetArtifact(release, target) {
  const [platform, arch, extra] = String(target || "").split(":");
  assert(!extra && ["windows", "macos"].includes(platform) && ["x64", "arm64"].includes(arch),
    "Set OC_PUBLIC_TARGET to windows:x64, macos:x64, or macos:arm64.");
  const artifact = release.artifacts.find((value) => value.platform === platform && value.arch === arch);
  assert(artifact, `Release ${release.version} has no ${target} artifact.`);
  return artifact;
}

export function expectedCatalog(release) {
  return { ...release, artifacts: release.artifacts.map((artifact) => ({
    ...artifact, available: true, url: `/downloads/oc/${release.version}/${artifact.filename}`,
  })) };
}

export async function releaseDescriptorPath(value) {
  const path = value ? resolve(value) : resolve(root, "downloads", "release.json");
  if (value) assert(isAbsolute(value) && !value.split(/[\\/]/).some((segment) => segment === "." || segment === ".."),
    "Explicit public-acquisition descriptor path must be absolute and normalized.");
  const details = await lstat(path);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size <= 1024 * 1024,
    "Public-acquisition descriptor must be one bounded owned regular file.");
  const canonical = await realpath(path);
  if (value) assert.equal(relative(path, canonical), "", "Public-acquisition descriptor path cannot traverse a linked directory.");
  return canonical;
}

export function verifyCatalog(release, catalog) {
  assert.deepEqual(catalog, expectedCatalog(release),
    "Public catalog differs from the repository-approved release descriptor or has unavailable artifacts.");
}

export function artifactHandoffPath(directory, artifact, fullDownload) {
  if (!directory) return null;
  assert(fullDownload, "Artifact handoff requires OC_PUBLIC_ACQUISITION_FULL=1.");
  assert.equal(typeof artifact?.filename, "string", "Artifact handoff requires a filename.");
  assert(!/[\\/]/.test(artifact.filename) && artifact.filename !== "." && artifact.filename !== "..",
    "Artifact handoff requires a plain filename, not a path.");
  const root = resolve(directory);
  const destination = resolve(root, artifact.filename);
  assert.equal(destination, join(root, artifact.filename), "Artifact handoff filename escaped its directory.");
  return destination;
}

export async function websiteAdmissionCookie(value, origin, now = Date.now()) {
  if (!value) return null;
  assert(isAbsolute(value) && resolve(value) === value,
    "Website admission cookie jar must be an absolute normalized path.");
  const details = await lstat(value);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size <= 16 * 1024,
    "Website admission cookie jar must be one bounded owned regular file.");
  if (process.platform !== "win32") {
    assert.equal(details.mode & 0o777, 0o600, "Website admission cookie jar must have mode 0600.");
  }
  const rows = (await readFile(value, "utf8")).split(/\r?\n/).flatMap((line) => {
    const httpOnly = line.startsWith("#HttpOnly_");
    if (!line || (line.startsWith("#") && !httpOnly)) return [];
    const fields = (httpOnly ? line.slice("#HttpOnly_".length) : line).split("\t");
    return fields.length === 7 ? [{ fields, httpOnly }] : [];
  });
  const matches = rows.filter(({ fields }) => fields[5] === "oc_preview_access");
  assert.equal(matches.length, 1, "Website admission jar must contain exactly one OC preview session.");
  const { fields, httpOnly } = matches[0];
  const [domain, , path, secure, expires, name, cookieValue] = fields;
  const host = new URL(origin).hostname;
  const cookieDomain = domain.replace(/^\./, "");
  assert(host === cookieDomain || host.endsWith(`.${cookieDomain}`),
    "Preview cookie does not belong to the acquisition origin.");
  assert.equal(path, "/", "Preview cookie must be scoped to the website root.");
  assert.equal(secure, "TRUE", "Preview cookie must be Secure.");
  assert(httpOnly, "Preview cookie must be HttpOnly.");
  assert(/^[1-9][0-9]{9,}$/.test(expires) && Number(expires) * 1000 > now,
    "Preview cookie is expired or has an invalid expiry.");
  assert(cookieValue && cookieValue.length <= 512 && !/\s/.test(cookieValue),
    "Preview cookie value is invalid.");
  return { name, value: cookieValue, url: origin + "/", expires: Number(expires),
    httpOnly: true, secure: true, sameSite: "Lax" };
}

async function digest(path) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk);
  return hash.digest("hex");
}

async function run() {
  const { chromium } = desktopRequire("playwright");
  const allowedHosts = (process.env.OC_PUBLIC_ALLOWED_HOSTS || defaultHosts.join(","))
    .split(",").map((value) => value.trim()).filter(Boolean);
  const origin = publicOrigin(process.env.OC_PUBLIC_ORIGIN, allowedHosts);
  const descriptor = await releaseDescriptorPath(process.env.OC_PUBLIC_RELEASE_DESCRIPTOR);
  const release = validateReleaseDescriptor(JSON.parse(await readFile(descriptor, "utf8")));
  const artifact = targetArtifact(release, process.env.OC_PUBLIC_TARGET);
  const fullDownload = process.env.OC_PUBLIC_ACQUISITION_FULL === "1";
  const output = resolve(root, process.env.OC_PUBLIC_ACQUISITION_OUTPUT || "test-results/public-acquisition");
  const handoff = artifactHandoffPath(process.env.OC_PUBLIC_ACQUISITION_ARTIFACT_DIR, artifact, fullDownload);
  const temporary = await mkdtemp(join(tmpdir(), "oc-public-acquisition-"));
  await mkdir(output, { recursive: true });
  const browser = await chromium.launch({ headless: process.env.OC_PUBLIC_ACQUISITION_HEADED !== "1" });
  const context = await browser.newContext({ acceptDownloads: true, viewport: { width: 1440, height: 1000 } });
  const machineContext = await browser.newContext();
  const admission = await websiteAdmissionCookie(process.env.CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR, origin);
  if (admission) await context.addCookies([admission]);
  const page = await context.newPage();
  const expectedUrl = `/downloads/oc/${release.version}/${artifact.filename}`;
  let passed = false;
  try {
    const navigation = await page.goto(origin + "/", { waitUntil: "domcontentloaded", timeout: 60_000 });
    assert(navigation, "Website navigation returned no response.");
    assert.equal(navigation.status(), 200, "Public website did not return HTTP 200.");
    assert.equal(new URL(page.url()).origin, origin, "Public website redirected to another origin or login service.");

    // Machine acquisition deliberately uses a separate cookie-free context.
    // The browser-only preview gate must never become a product credential.
    const catalogResponse = await machineContext.request.get(`${origin}/downloads/catalog.json`, { maxRedirects: 0 });
    assert.equal(catalogResponse.status(), 200, "Public download catalog is unavailable.");
    assert.match(catalogResponse.headers()["content-type"] || "", /^application\/json(?:;|$)/,
      "Public download catalog returned HTML or another non-JSON response.");
    verifyCatalog(release, await catalogResponse.json());

    const range = await machineContext.request.get(origin + expectedUrl, {
      headers: { Range: "bytes=0-63" }, maxRedirects: 0,
    });
    assert.equal(range.status(), 206, "Native download did not honor an exact byte range.");
    assert.equal(range.headers()["content-type"], artifact.contentType, "Native download MIME type changed.");
    assert.equal(range.headers()["content-range"], `bytes 0-63/${artifact.size}`, "Native download size changed.");
    assert.equal(range.headers()["content-disposition"], `attachment; filename="${artifact.filename}"`,
      "Native download filename changed.");
    assert.equal((await range.body()).byteLength, 64, "Native range returned the wrong byte count.");

    const link = page.locator(`[data-native-download][download="${artifact.filename}"]`);
    await assert.doesNotReject(() => link.waitFor({ state: "visible", timeout: 30_000 }),
      "The public first page has no visible native download link; acquisition must not require sign-in.");
    assert.equal(await link.getAttribute("href"), expectedUrl, "Website download link is not the approved same-origin file.");

    let downloaded = null;
    if (fullDownload) {
      const [download] = await Promise.all([
        page.waitForEvent("download", { timeout: 60_000 }),
        link.click(),
      ]);
      assert.equal(download.suggestedFilename(), artifact.filename, "Browser received the wrong download filename.");
      downloaded = join(temporary, artifact.filename);
      await download.saveAs(downloaded);
      const downloadedStat = await stat(downloaded);
      assert.equal(downloadedStat.size, artifact.size, "Browser-downloaded installer has the wrong size.");
      assert.equal(await digest(downloaded), artifact.sha256, "Browser-downloaded installer failed SHA-256 verification.");
      if (handoff) {
        await mkdir(dirname(handoff), { recursive: true });
        await copyFile(downloaded, handoff, constants.COPYFILE_EXCL);
      }
    }

    const receipt = {
      schema: "oc.public-acquisition/1",
      checked_at: new Date().toISOString(),
      origin,
      page_url: page.url(),
      target: process.env.OC_PUBLIC_TARGET,
      release: release.version,
      filename: artifact.filename,
      size: artifact.size,
      sha256: artifact.sha256,
      browser_downloaded: fullDownload,
      artifact_handoff: handoff ? artifact.filename : null,
      machine_acquisition_authenticated: false,
    };
    await page.screenshot({ path: resolve(output, `${artifact.platform}-${artifact.arch}.png`), fullPage: true });
    await writeFile(resolve(output, `${artifact.platform}-${artifact.arch}.json`), JSON.stringify(receipt, null, 2) + "\n");
    passed = true;
    console.log(`PASS: ${origin} exposes ${artifact.filename}${fullDownload ? " and the browser-downloaded bytes match" : " with verified catalog/range metadata"}.`);
  } finally {
    if (!passed && !page.isClosed()) {
      await page.screenshot({ path: resolve(output, `${artifact.platform}-${artifact.arch}-failed.png`), fullPage: true })
        .catch(() => {});
    }
    await context.close();
    await machineContext.close();
    await browser.close();
    await rm(temporary, { recursive: true, force: true });
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  run().catch((error) => {
    console.error(`FAIL: public acquisition: ${error.message}`);
    process.exitCode = 1;
  });
}
