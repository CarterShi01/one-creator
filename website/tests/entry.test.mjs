import assert from "node:assert/strict";
import { test } from "node:test";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { instanceAppUrl } from "../src/workspace-url.js";
import { platformHint, renderDownloads } from "../src/download-view.js";
import { loadPublication, release } from "../scripts/desktop-downloads.mjs";

test("existing Workspace access allows only credential-free secure origins or loopback", () => {
  assert.equal(instanceAppUrl("https://work.example.test:8443"), "https://work.example.test:8443/cockpit");
  assert.equal(instanceAppUrl("http://127.0.0.1:8000"), "http://127.0.0.1:8000/cockpit");
  assert.equal(instanceAppUrl("http://localhost:8000"), "http://localhost:8000/cockpit");
  assert.equal(instanceAppUrl("http://[::1]:8000"), "http://[::1]:8000/cockpit");
  for (const value of ["javascript:alert(1)", "file:///C:/", "https://user:pass@work.test",
    "http://remote.test", "https://work.test/cockpit", "https://work.test?token=x", "https://work.test#claim=x",
    "http://localhost.attacker.test", "//work.test", "not a URL"]) {
    assert.throws(() => instanceAppUrl(value), undefined, value);
  }
});

test("Safari Intel user agent never implies an Apple architecture", () => {
  const hint = platformHint("MacIntel", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.0 Safari/605.1");
  assert.match(hint, /Choose Apple Silicon or Intel/);
  assert.match(platformHint("Win32"), /x64/);
  assert.match(platformHint("Linux"), /Choose your computer/);
  assert.match(platformHint("MacIntel", "iPad"), /mobile/);
});

test("unavailable catalog renders no native link or success-shaped fallback", async () => {
  const { catalog } = await loadPublication({ artifactDirectory: fileURLToPath(new URL("./nonexistent-artifacts", import.meta.url)) });
  const html = renderDownloads(catalog);
  assert.equal((html.match(/Download unavailable/g) || []).length, 3);
  assert.doesNotMatch(html, /href=|data-native-download/);
  assert.match(html, /SHA-256 \(expected\)/);
});

test("public entry keeps downloads independent from authentication", async () => {
  const [index, main, start] = await Promise.all(["../index.html", "../src/main.js", "../start.html"].map(
    (path) => readFile(new URL(path, import.meta.url), "utf8")));
  assert.match(index, /data-instance-form/);
  assert.match(index, /href="\/account"/);
  assert.match(start, /href="\/#downloads"/);
  assert.doesNotMatch(index + main + start, /Open Console|create-cockpit|\/console|VITE_PRIMARY_URL|VITE_CONSOLE_URL/);
  assert.doesNotMatch(main, /\/api\/home/);
  const accountFunction = main.slice(main.indexOf("async function reflectAccountState"), main.indexOf("async function refreshDownloads"));
  assert.doesNotMatch(accountFunction, /data-download-cta|data-native-download|hidden\s*=/);
  assert.match(index, /href="contextoctopus:\/\/open"/);
});

test("public and recovery edge configs serve only the exact immutable native files", async () => {
  for (const filename of ["contextoctopus.unified.nginx.conf", "contextoctopus.fallback.nginx.conf"]) {
    const nginx = await readFile(new URL(`../operations/${filename}`, import.meta.url), "utf8");
    assert.match(nginx, /location = \/downloads\/catalog\.json/);
    assert.match(nginx, /location \^~ \/downloads\/ \{\s*return 404;/);
    for (const artifact of release.artifacts) {
      const url = `/downloads/oc/${release.version}/${artifact.filename}`;
      const block = nginx.slice(nginx.indexOf(`location = ${url} {`)).split("\n}")[0];
      assert.match(block, /gzip off;/);
      assert.match(block, /max_ranges 1;/);
      assert(block.includes(`default_type ${artifact.contentType};`));
      assert(block.includes(`alias /var/www/contextoctopus/current${url};`));
      assert(block.includes(`Content-Disposition 'attachment; filename="${artifact.filename}"'`));
      assert(block.includes('Cache-Control "public, max-age=31536000, immutable";'));
      assert.doesNotMatch(block, /proxy_pass|try_files|rewrite/);
    }
  }
  const unified = await readFile(new URL("../operations/contextoctopus.unified.nginx.conf", import.meta.url), "utf8");
  assert.match(unified, /location = \/account \{\s*rewrite \^ \/index\.html last;/);
  assert.match(unified, /location = \/desktop-auth \{\s*rewrite \^ \/index\.html last;/);
  assert.match(unified, /return 308 \/account\$is_args\$args;/);
  assert.match(unified, /return 308 "\/#downloads";/);
});
