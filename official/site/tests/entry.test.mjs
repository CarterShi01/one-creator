import assert from "node:assert/strict";
import { test } from "node:test";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { bi, expandBilingual } from "../src/bilingual.js";
import { detectPlatform, recommendedArtifact, renderDownloads } from "../src/download-view.js";
import { preferredLanguage } from "../src/i18n.js";
import { loadPublication, release, transformReleaseHtml } from "../scripts/desktop-downloads.mjs";

const read = (path) => readFile(new URL(path, import.meta.url), "utf8");
const page = async (path) => transformReleaseHtml(expandBilingual(await read(path)));
const safariOnAnyMac = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.0 Safari/605.1";
const everythingAvailable = { ...release, artifacts: release.artifacts.map((artifact) => ({
  ...artifact, available: true, url: `/downloads/oc/${release.version}/${artifact.filename}`,
})) };

test("every page says everything in both languages", async () => {
  assert.equal(bi("Open", "打开"), '<span lang="en">Open</span><span lang="zh">打开</span>');
  assert.throws(() => expandBilingual("<p>{{only English}}</p>"));
  for (const path of ["../index.html", "../privacy.html"]) {
    const html = await page(path);
    assert.doesNotMatch(html, /\{\{|\}\}|\|\|/, path);
    const english = (html.match(/<span lang="en">/g) || []).length;
    assert(english > 10, path);
    assert.equal((html.match(/<span lang="zh">/g) || []).length, english, path);
    assert.match(html, /data-lang-toggle/, path);
    // The page is complete in English when its script never runs.
    assert.match(html, /<html lang="en"/);
    assert.match(html, /<noscript><style>body \{ opacity: 1 !important/);
  }
});

test("the language follows the visitor's browser and defaults to English", () => {
  assert.equal(preferredLanguage(["zh-CN", "en"]), "zh");
  assert.equal(preferredLanguage(["zh-Hant-TW"]), "zh");
  assert.equal(preferredLanguage(["en-GB", "zh-CN"]), "en");
  assert.equal(preferredLanguage(["fr-FR", "zh-CN"]), "zh");
  assert.equal(preferredLanguage(["fr-FR"]), "en");
  assert.equal(preferredLanguage([undefined]), "en");
});

test("the main download button offers active Windows and never offers a frozen Mac build", () => {
  // Safari reports every Mac as Intel, so the chip stays unknown unless the browser states it.
  assert.deepEqual(detectPlatform("MacIntel", safariOnAnyMac), { os: "macos", arch: null });
  assert.deepEqual(detectPlatform("macOS", "", "arm"), { os: "macos", arch: "arm64" });
  assert.deepEqual(detectPlatform("macOS", "", "x86"), { os: "macos", arch: "x64" });
  assert.deepEqual(detectPlatform("Win32"), { os: "windows", arch: "x64" });
  assert.equal(detectPlatform("Linux x86_64").os, "linux");
  assert.equal(detectPlatform("MacIntel", "iPad").os, "mobile");
  assert.equal(detectPlatform("", "Android").os, "mobile");
  const pick = (visitor) => recommendedArtifact(everythingAvailable, visitor)?.filename;
  assert.equal(pick({ os: "macos", arch: null }), undefined);
  assert.equal(pick({ os: "macos", arch: "x64" }), undefined);
  assert.equal(pick({ os: "windows", arch: "x64" }), `OC-${release.version}-win-x64.exe`);
  for (const os of ["linux", "mobile", "unknown"]) assert.equal(pick({ os, arch: null }), undefined);
});

test("a download that is not published renders no link and no main-button target", async () => {
  const { catalog } = await loadPublication({ artifactDirectory: fileURLToPath(new URL("./nonexistent-artifacts", import.meta.url)) });
  const html = renderDownloads(catalog);
  assert.equal((html.match(/Not available yet/g) || []).length, 1);
  assert.equal((html.match(/Frozen while Windows is completed/g) || []).length, 2);
  assert.doesNotMatch(html, /href=|data-native-download/);
  assert.match(html, /SHA-256 \(expected\)/);
  assert.equal(recommendedArtifact(catalog, { os: "windows", arch: "x64" }), null);
});

test("published downloads are plain links with their checksums", () => {
  const html = renderDownloads(everythingAvailable);
  for (const artifact of release.artifacts) {
    assert(html.includes(`href="/downloads/oc/${release.version}/${artifact.filename}" download="${artifact.filename}" data-native-download`));
    assert(html.includes(artifact.sha256));
  }
  assert.equal((html.match(/data-native-download/g) || []).length, release.artifacts.length);
  assert.match(html, /after you choose Save[\s\S]*Ctrl\+J[\s\S]*choose Resume once/);
  assert.match(html, /选择“保存”[\s\S]*Ctrl\+J[\s\S]*请选择一次“恢复”/);
});

test("the home page offers exactly two ways to run OC and invents no third", async () => {
  const index = await page("../index.html");
  // Links already shipped in the product point at these two places.
  assert.match(index, /id="downloads"/);
  assert.match(index, /id="linux-headless"/);
  assert.match(index, /On this computer/);
  assert.match(index, /On your own server/);
  assert.match(index, /<code>contextoctopus<\/code>/);
  assert.doesNotMatch(index, /Recommended cloud|Coming later|Docker Engine|Compose|Marketplace/);
  assert.doesNotMatch(index, /href="[^"]*(?:\.AppImage|\.deb|\.rpm|linux[^"]*\.tar)/i);
  assert.equal(release.scope, "windows-first");
  assert.equal(release.artifacts.length, 1);
});

test("downloads never depend on signing in; signing in only changes where a visitor lands", async () => {
  const [index, main] = await Promise.all([page("../index.html"), read("../src/main.js")]);
  assert.match(index, /href="\/account"/);
  assert.match(index, /No sign-up to download/);
  assert.doesNotMatch(index + main, /Open Console|create-cockpit|\/console|VITE_PRIMARY_URL|VITE_CONSOLE_URL|data-instance-form/);
  // The website asks only the official account service, never an OC.
  assert.match(main, /fetch\("\/api\/home"/);
  assert.doesNotMatch(main, /\/api\/me\b|\/cockpit|\/v1\//);
  const account = main.slice(main.indexOf("async function enterAccount"), main.indexOf("const hero ="));
  assert.match(account, /window\.location\.replace\("\/account"\)/);
  assert.match(account, /arrivedForThisPage/);
  assert.doesNotMatch(account, /data-native-download|data-hero-download|hidden\s*=/);
  assert.match(main, /fetch\("\/downloads\/catalog\.json", \{ credentials: "same-origin"/);
  assert.doesNotMatch(main, /fetch\("\/downloads\/catalog\.json", \{ credentials: "omit"/);
  assert.doesNotMatch(main, /showSaveFilePicker|createWritable|parallel download/i);
});

test("public and recovery edge configs serve only exact native OC and Autopilot files", async () => {
  for (const filename of ["contextoctopus.unified.nginx.conf", "contextoctopus.fallback.nginx.conf"]) {
    const nginx = await readFile(new URL(`../operations/${filename}`, import.meta.url), "utf8");
    assert.match(nginx, /location = \/downloads\/catalog\.json/);
    assert.match(nginx, /location = \/downloads\/release\.json/);
    assert.match(nginx, /location = \/downloads\/release\.json\.sig/);
    assert.match(nginx, /location \^~ \/downloads\/ \{\s*return 404;/);
    assert.match(nginx, /location = \/autopilot\/install\.sh \{[\s\S]*?auth_request off;[\s\S]*?contextoctopus-autopilot\/current\/install\.sh;/);
    assert.match(nginx, /location = \/autopilot\/release\.json \{[\s\S]*?contextoctopus-autopilot\/current\/release\.json;/);
    assert.match(nginx, /location ~ \^\/autopilot\/\(oc-autopilot-[\s\S]*?-linux-\(\?:x86_64\|arm64\)[\s\S]*?\.tar\\\.xz/);
    assert.match(nginx, /location \/autopilot\/ \{ return 404; \}/);
    assert.doesNotMatch(nginx, /oc-autopilot-[^\n]*\.tar\\\.gz/);
    if (filename.endsWith("fallback.nginx.conf")) {
      assert.match(nginx, /location = \/_oc_preview_download_check \{\s*internal;[\s\S]*?\/api\/preview\/session;/);
      assert.match(nginx, /location = \/server\/catalog\.json \{\s*auth_request \/_oc_preview_download_check;/);
      assert.match(nginx, /location = \/autopilot\/release\.json \{\s*auth_request \/_oc_preview_download_check;/);
      assert.match(nginx, /location ~ \^\/autopilot\/[\s\S]*?\{\s*auth_request \/_oc_preview_download_check;/);
    }
    for (const artifact of release.artifacts) {
      const url = `/downloads/oc/${release.version}/${artifact.filename}`;
      if (!artifact.available) {
        assert.doesNotMatch(nginx, new RegExp(`location = ${url.replaceAll(".", "\\\\.")} \\{`));
        assert(!nginx.includes(`filename="${artifact.filename}"`));
        continue;
      }
      const block = nginx.slice(nginx.indexOf(`location = ${url} {`)).split("\n}")[0];
      assert.match(block, /gzip off;/);
      assert.match(block, /max_ranges 1;/);
      assert(block.includes(`default_type ${artifact.contentType};`));
      assert(block.includes(`alias /var/www/contextoctopus/current${url};`));
      assert(block.includes(`Content-Disposition 'attachment; filename="${artifact.filename}"'`));
      assert(block.includes('Cache-Control "public, max-age=31536000, immutable";'));
      assert.doesNotMatch(block, /proxy_pass|try_files|rewrite/);
    }
    assert.match(nginx, /location = \/v2 \{ return 404; \}/);
    assert.match(nginx, /location \^~ \/v2\/ \{ return 404; \}/);
  }
  const unified = await readFile(new URL("../operations/contextoctopus.unified.nginx.conf", import.meta.url), "utf8");
  assert.match(unified, /location = \/account \{\s*alias \/var\/www\/contextoctopus\/current\/account\.html;/);
  assert.match(unified, /location = \/desktop-auth \{\s*return 308 \/account;/);
  assert.match(unified, /return 308 \/account\$is_args\$args;/);
  assert.match(unified, /return 308 "\/#downloads";/);
});

test("the temporary preview gate protects browser routes without blocking native onboarding", async () => {
  const [page, script, nginx, compose] = await Promise.all([
    readFile(new URL("../public/preview-access.html", import.meta.url), "utf8"),
    readFile(new URL("../public/preview-access.js", import.meta.url), "utf8"),
    readFile(new URL("../operations/contextoctopus.unified.nginx.conf", import.meta.url), "utf8"),
    readFile(new URL("../../../deployment/official/official-home.compose.yaml", import.meta.url), "utf8"),
  ]);
  assert.match(page, /Private preview · OC/);
  assert.match(page, /内测码/);
  assert.match(page, /Access stays on this browser for 30 days\./);
  assert.match(page, /本浏览器将在 30 天内保持访问权限。/);
  assert.doesNotMatch(page, /seven days|七天/);
  assert.match(page, /name="robots" content="noindex,nofollow,noarchive"/);
  assert.doesNotMatch(page + script, /OC-PREVIEW-[A-Z0-9-]{12,}|ACCESS_CODE_SHA256|SESSION_SECRET/);
  assert.match(script, /fetch\("\/api\/preview\/access"/);
  assert.doesNotMatch(script, /localStorage|sessionStorage/);
  assert.match(script, /body: JSON\.stringify\(\{ code: input\.value \}\)/);

  assert.match(nginx, /^auth_request \/_oc_preview_access_check;$/m);
  assert.match(nginx, /^error_page 401 =200 \/preview-access\.html;$/m);
  assert.match(nginx, /location = \/_oc_preview_access_check \{\s*internal;\s*auth_request off;/);
  assert.match(nginx, /proxy_pass http:\/\/127\.0\.0\.1:18787\/api\/preview\/session;/);
  assert.match(nginx, /location = \/api\/preview\/access \{\s*auth_request off;/);
  assert.match(nginx, /location = \/api\/health \{\s*auth_request off;/);
  assert.match(nginx, /location = \/api\/home\/identity-handoff\/keys \{\s*auth_request off;\s*limit_except GET/);
  assert.match(nginx, /location = \/api\/instances\/registration-challenges \{\s*auth_request off;\s*limit_except POST/);
  assert.match(nginx, /location = \/api\/instances\/claims \{\s*auth_request off;\s*limit_except POST/);
  assert.match(nginx, /location ~ \^\/api\/instances\/claims\/\[A-Za-z0-9_-\]\+\/exchange\$ \{\s*auth_request off;/);
  assert.match(nginx, /location ~ \^\/api\/instances\/\[A-Za-z0-9\._~-\]\+\/activation\$ \{\s*auth_request off;/);
  assert.match(nginx, /location = \/install\.sh \{[\s\S]*?auth_request off;[\s\S]*?alias \/var\/www\/contextoctopus\/current\/install\.sh;/);
  assert.match(nginx, /location = \/server\/catalog\.json \{[\s\S]*?alias \/var\/www\/contextoctopus\/current\/server\/catalog\.json;/);
  assert.match(nginx, /location = \/autopilot\/install\.sh \{[\s\S]*?auth_request off;[\s\S]*?contextoctopus-autopilot\/current\/install\.sh;/);
  assert.match(nginx, /location = \/autopilot\/release\.json \{[\s\S]*?contextoctopus-autopilot\/current\/release\.json;/);
  assert.match(nginx, /location ~ \^\/autopilot\/\(oc-autopilot-[\s\S]*?-linux-\(\?:x86_64\|arm64\)[\s\S]*?\.tar\\\.xz/);
  assert.match(nginx, /location \/autopilot\/ \{ return 404; \}/);
  assert.match(nginx, /X-Robots-Tag "noindex, nofollow, noarchive"/);

  assert.match(compose, /OC_PREVIEW_ACCESS_CODE_SHA256: \$\{OC_PREVIEW_ACCESS_CODE_SHA256:-\}/);
  assert.match(compose, /OC_PREVIEW_SESSION_SECRET_B64: \$\{OC_PREVIEW_SESSION_SECRET_B64:-\}/);
});

test("the operator creates a preview cookie without exposing the code in argv or environment", async () => {
  const helper = await readFile(new URL("../operations/create-preview-cookie.sh", import.meta.url), "utf8");
  assert.match(helper, /read -r -s[\s\S]*<\/dev\/tty/);
  assert.match(helper, /--data-binary @-/);
  assert.match(helper, /oc_preview_access/);
  assert.doesNotMatch(helper, /export CODE|--data(?:-raw)?\s+["']?\$CODE/);
});
