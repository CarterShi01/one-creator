import { readFile, readdir, stat } from "node:fs/promises";
import { releasePresentation, signingPresentation, validateReleaseDescriptor } from "../src/release-contract.js";

const root = new URL("../", import.meta.url);

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const [index, account, privacy, sitemap, manifestSource, nginx, canonicalNginx, edgeBootstrap, serviceWorkerPolicy, installer, rollback, deployer, appNginx, assetNames] = await Promise.all([
  readFile(new URL("dist/index.html", root), "utf8"),
  readFile(new URL("dist/account.html", root), "utf8"),
  readFile(new URL("dist/privacy.html", root), "utf8"),
  readFile(new URL("dist/sitemap.xml", root), "utf8"),
  readFile(new URL("dist/site.webmanifest", root), "utf8"),
  readFile(new URL("operations/contextoctopus.unified.nginx.conf", root), "utf8"),
  readFile(new URL("operations/contextoctopus.nginx.conf", root), "utf8"),
  readFile(new URL("operations/bootstrap-edge.sh", root), "utf8"),
  readFile(new URL("../../frontend/web/src/pwa/policy.js", root), "utf8"),
  readFile(new URL("operations/install-unified-entry.sh", root), "utf8"),
  readFile(new URL("operations/rollback-unified-entry.sh", root), "utf8"),
  readFile(new URL("operations/deploy-static.sh", root), "utf8"),
  readFile(new URL("operations/oc-cockpit-next-app.conf", root), "utf8"),
  readdir(new URL("dist/assets/", root)),
]);

const homeAsset = assetNames.find((name) => /^home-.*\.js$/.test(name));
assert(homeAsset, "website build has no hashed home entry");
const homeScript = await readFile(new URL(`dist/assets/${homeAsset}`, root), "utf8");
const manifest = JSON.parse(manifestSource);
const edgeQueryKeys = nginx.match(/\(\^\|&\)\(([^)]+)\)=/)?.[1].split("|") ?? [];
const serviceWorkerQueryKeys = [...(serviceWorkerPolicy.match(
  /const ROOT_VIEWS = new Set\(\[([\s\S]*?)\]\);/,
)?.[1].matchAll(/"([^"]+)"/g) ?? [])].map((match) => match[1]);
const [stagingNginx, stagingPublisher, stagingInstaller, stagingWorkflow] = await Promise.all([
  readFile(new URL("operations/contextoctopus.staging.nginx.conf", root), "utf8"),
  readFile(new URL("operations/publish-staging-candidate.sh", root), "utf8"),
  readFile(new URL("operations/install-staging-candidate.sh", root), "utf8"),
  readFile(new URL("../../.github/workflows/desktop-release-stage.yml", root), "utf8"),
]);

assert(index.includes('src="/contextoctopus/assets/'), "homepage assets are not isolated below /contextoctopus/");
assert(!index.includes("%VITE_SOCIAL_IMAGE_URL%"), "social image URL was not resolved at build time");
assert((index.match(/content="https:\/\/[^\"]+\/social-card\.png"/g) || []).length === 2, "homepage social cards do not use absolute fetchable URLs");
for (const [name, document] of [["homepage", index], ["account", account], ["privacy", privacy]]) {
  assert(document.includes("<style data-bundled-styles>"), `${name} stylesheet is not inlined`);
  assert(!document.includes('rel="stylesheet"'), `${name} retains a render-blocking stylesheet`);
  assert(!document.includes('rel="manifest"'), `${name} competes with the Cockpit PWA manifest`);
  assert(!/\{\{|\}\}/.test(document.replace(/<style[\s\S]*?<\/style>/g, "")), `${name} contains unexpanded bilingual shorthand`);
  assert(!document.includes("mailto:"), `${name} advertises an unverified email route`);
  assert(!document.includes("github.com/CarterShi01/one-creator"), `${name} exposes the private source repository`);
  // The page is hidden until its language is known; without scripts it must still appear.
  assert(/<noscript><style>body\s*\{\s*opacity:\s*1\s*!important/.test(document), `${name} stays hidden without JavaScript`);
}
assert(!assetNames.some((name) => name.endsWith(".css")), "build retains a redundant stylesheet asset");
assert(!assetNames.some((name) => name.endsWith(".map")), "public website build exposes source maps");
assert(!assetNames.some((name) => /^styles-.*\.js$/.test(name)), "build retains a stylesheet-only JavaScript chunk");
assert((index.match(/<span lang="en">/g) || []).length === (index.match(/<span lang="zh">/g) || []).length, "homepage languages are out of step");
assert(index.includes('href="/account"'), "homepage has no way to sign in");
assert(index.includes('href="#downloads"') && index.includes('id="downloads"'), "homepage has no download-first primary action");
assert(index.includes('id="linux-headless"'), "homepage lost the server-installation place that the product links to");
assert(!index.includes('href="/console') && !index.includes("create-cockpit"), "homepage retains the retired Console placement funnel");
assert(!index.includes('href="/cockpit"') && !index.includes("data-instance-form"), "public website guesses or asks for a private OC address");
assert(index.includes('<main id="main" tabindex="-1">'), "homepage skip link has no focusable target");
assert(privacy.includes('id="main" class="legal wrap" tabindex="-1"'), "privacy skip link has no focusable target");
assert(index.includes('href="/privacy.html"'), "homepage privacy link is not canonical");
assert(!index.includes('href="https://oc.enjoyapier.cloud"'), "homepage retains a legacy absolute app action");
assert(!homeScript.includes("github.com/CarterShi01/one-creator"), "public bundle exposes the private source repository");
assert(!homeScript.includes("setInterval") && !index.includes("infinite"), "homepage runs an unpausable automatic animation");
assert(homeScript.includes("/api/home"), "homepage does not ask the official account service whether the visitor is signed in");
assert(!homeScript.includes("/api/me"), "homepage probes an OC instead of the official account service");
assert(/location\.replace\(.\/account.\)/.test(homeScript), "a signed-in visitor is not taken to their own OC");
assert(index.includes("No sign-up to download"), "homepage gates acquisition on an account");
assert(account.includes('name="robots" content="noindex"'), "the signed-in home is indexable");
assert(account.includes("<title>My OC · ContextOctopus</title>"), "account document lost its title");
const catalog = JSON.parse(await readFile(new URL("dist/downloads/catalog.json", root), "utf8"));
validateReleaseDescriptor(catalog);
const edgeRelease = JSON.parse(await readFile(new URL("downloads/release.json", root), "utf8"));
validateReleaseDescriptor(edgeRelease);
const releaseState = releasePresentation(catalog);
assert(index.includes(releaseState.badge.en) && index.includes(releaseState.badge.zh) && index.includes(releaseState.note.en)
  && index.includes(releaseState.note.zh), "homepage conceals the validated release state");
assert(Boolean(releaseState.question) === index.includes("data-release-question"), "homepage release question does not match the release channel");
assert(!/%OC_(?:DESKTOP|RELEASE)_[A-Z_]+%/.test(index) && index.includes(`v${catalog.version}`), "website release state does not come from the validated download descriptor");
assert(catalog.scope === "windows-first" && catalog.artifacts.length === 1,
  "public catalog must name only the active Windows-first native platform");
for (const artifact of catalog.artifacts) {
  const signature = signingPresentation(artifact);
  assert(index.includes(signature.detail) && index.includes(artifact.sha256), "download list conceals artifact signing status or checksum");
  if (artifact.available) {
    assert(artifact.url === `/downloads/oc/${catalog.version}/${artifact.filename}`, "native link is not a same-origin immutable file");
    const { size } = await stat(new URL(`dist${artifact.url}`, root));
    assert(size === artifact.size, "published native file has wrong size");
    assert(index.includes(`href="${artifact.url}"`), "verified native installer has no no-JavaScript link");
  } else {
    assert(artifact.url === null && ["artifact-missing", "artifact-invalid"].includes(artifact.unavailableReason), "missing installer is advertised as available");
  }
}
assert(privacy.includes('name="robots" content="noindex"'), "privacy indexing policy changed unexpectedly");
assert(!sitemap.includes("privacy.html"), "noindex privacy notice remains in the sitemap");
assert(!/\/(?:[\w-]+\/)*(?:bootstrap|reset)(?=[/?'"])/.test(homeScript), "homepage retains a legacy credential route");
assert(privacy.includes('href="/"'), "privacy page does not return to the public root");
assert(manifest.start_url === "/", "website manifest does not return to the public product entry");
assert(manifest.icons?.every((icon) => !icon.src.startsWith("/")), "website manifest icons escape the active asset namespace");

assert(nginx.includes("location = / {"), "unified edge does not own the exact public root");
assert(nginx.includes("location = /app {"), "unified edge does not retire the legacy application route");
assert(nginx.includes("return 308 /account$is_args$args;"), "legacy application route does not preserve query state into Account");
assert(nginx.includes("location = /start {"), "unified edge does not own the legacy get-started route");
assert((nginx.match(/return 308 "\/#downloads";/g) || []).length >= 3, "legacy get-started routes do not enter the download section");
assert(nginx.includes("location = /account {") && nginx.includes("alias /var/www/contextoctopus/current/account.html;"), "public edge does not serve the official Account page");
assert(nginx.includes("location = /desktop-auth {\n    return 308 /account;"), "retired native sign-in does not hand off to Account");
assert(appNginx.includes("location /api/ {") && appNginx.includes("proxy_pass http://127.0.0.1:18787;"), "native-auth API no longer reaches the isolated official identity service");
assert(!appNginx.includes("proxy_pass http://127.0.0.1:8787;"), "Official Home still collides with the private OC Edge port");
assert(!nginx.includes("location /api/native-auth/"), "website overrides the official identity API authority");
assert(nginx.includes("location = /downloads/catalog.json {") && nginx.includes("location ^~ /downloads/ {"), "public download namespace has no catalog or fail-closed fallback");
assert(nginx.includes("location = /install.sh {") && nginx.includes("auth_request off;")
  && nginx.includes("alias /var/www/contextoctopus/current/install.sh;")
  && nginx.includes("location = /server/catalog.json {")
  && nginx.includes("alias /var/www/contextoctopus/current/server/catalog.json;"),
"credential-free Linux acquisition is not wired to the verified site publication");
assert(nginx.includes("location = /hosting/install.sh {")
  && nginx.includes("alias /var/www/contextoctopus-hosting/current/install.sh;")
  && nginx.includes("location = /hosting/release.json {")
  && nginx.includes("-(?:windows-x86_64|macos-arm64|linux-(?:x86_64|arm64))\\.tar\\.xz")
  && nginx.includes("location ^~ /hosting/.incoming { return 404; }")
  && nginx.includes("location /hosting/ { return 404; }")
  && !nginx.includes(".tar\\.gz"),
"native hosting component acquisition is not exact, credential-free and fail-closed");
assert(nginx.includes("location = /v2 { return 404; }")
  && nginx.includes("location ^~ /v2/ { return 404; }"), "held product package namespace falls through to the website");
for (const artifact of edgeRelease.artifacts) {
  const url = `/downloads/oc/${edgeRelease.version}/${artifact.filename}`;
  if (artifact.available) {
    assert(nginx.includes(`location = ${url} {`) && nginx.includes(`alias /var/www/contextoctopus/current${url};`), "available native installer has no exact static public route");
    assert(nginx.includes(`filename="${artifact.filename}"`), "native download is not an attachment");
  } else {
    assert(!nginx.includes(`location = ${url} {`) && !nginx.includes(`filename="${artifact.filename}"`), "unavailable native installer retains a public byte route");
  }
}
assert(nginx.includes("try_files /index.html =404;"), "public root has no fail-closed website document");
assert(nginx.includes("|seed|sel|setup)="), "Cockpit query-route compatibility is missing");
assert(!/omnigent_auth|oidc_resume|\|workbench\|/.test(nginx), "retired Workbench sign-in parameters still route to Cockpit");
assert(nginx.includes("location ^~ /contextoctopus/assets/"), "website asset namespace is missing");
assert(nginx.includes("location = /contextoctopus/site.webmanifest"), "website manifest has no exact route");
assert(nginx.includes("default_type application/manifest+json"), "website manifest has no standard media type");
assert(nginx.includes("style-src 'self' 'unsafe-inline'"), "website CSP does not allow the bundled inline stylesheet");
assert((nginx.match(/add_header Content-Security-Policy/g) || []).length >= 4, "compatibility documents do not retain the website CSP");
assert((nginx.match(/add_header Strict-Transport-Security/g) || []).length >= 6, "website routes do not consistently establish HSTS");
assert(canonicalNginx.includes("include /etc/nginx/snippets/oc-cockpit-next-app.conf;"), "canonical host does not include Cockpit");
assert(canonicalNginx.includes("include /etc/nginx/snippets/contextoctopus-unified.conf;"), "canonical host does not include the public entry");
assert(!canonicalNginx.includes("location /assets/"), "canonical host reintroduces the official/site/Cockpit asset collision");
assert(edgeBootstrap.includes('"$HERE/contextoctopus.unified.nginx.conf"'), "canonical bootstrap does not publish the unified route contract");
assert(edgeBootstrap.includes("https://contextoctopus.com/account") && edgeBootstrap.includes("308 https://contextoctopus.com/account"), "canonical bootstrap does not smoke Account and the retired native sign-in redirect");
assert(edgeBootstrap.includes("?v=projects"), "canonical bootstrap does not smoke an application deep link");
assert(edgeQueryKeys.length > 50, "unified edge query allowlist was not parsed");
assert(serviceWorkerQueryKeys.length > 50, "service worker application query allowlist was not parsed");
assert(serviceWorkerQueryKeys.every((key) => edgeQueryKeys.includes(key)), `unified edge omits active application-root query keys: ${serviceWorkerQueryKeys.filter((key) => !edgeQueryKeys.includes(key)).join(", ")}`);
const retiredQueryKeys = ["assistant_session", "notebook", "notebook_session", "note"];
assert(retiredQueryKeys.every((key) => edgeQueryKeys.includes(key) && !serviceWorkerQueryKeys.includes(key)), "retired query keys must remain edge-only bookmark compatibility");
assert(installer.includes("oc-cockpit.pre-contextoctopus-unified"), "installer has no exact pre-change backup");
assert(installer.includes("contextoctopus-unified.last-good.conf"), "installer does not snapshot the immediate last-known-good route snippet");
assert(installer.includes("oc-cockpit-desktop-map.conf") && installer.includes("DESKTOP_MAP_INCLUDE"), "installer does not install the HTTP document map required by the unified route");
assert(installer.includes("/rollback/site") && installer.includes("/rollback/snippet") && installer.includes("/rollback/desktop-map"), "installer cannot restore the exact pre-attempt Nginx state");
assert(installer.includes("/usr/sbin/nginx -t"), "installer does not validate Nginx before reload");
assert(installer.includes("CONTEXTOCTOPUS_PREVIEW_ACCESS_CODE") && installer.includes("preview.cookies"), "installer cannot smoke an enabled private-preview gate");
assert(rollback.includes("oc-cockpit.pre-contextoctopus-unified"), "rollback does not restore the exact backup");
assert(rollback.includes("contextoctopus-unified.last-good.conf"), "rollback cannot restore the immediate last-known-good route snippet");
assert(deployer.includes("test -f dist/account.html"), "website deployer does not require the account document");
assert(stagingNginx.includes("root /var/www/contextoctopus-staging/current;"), "staging edge does not use its isolated document root");
assert(!stagingNginx.includes("/var/www/contextoctopus/current"), "staging edge can read the production website root");
assert(stagingNginx.includes("location = /install.sh {\n    return 404;")
  && stagingNginx.includes("location = /server/catalog.json {\n    return 404;"), "staging exposes unreviewed Linux acquisition");
assert(stagingNginx.includes("try_files $uri =404;") && stagingNginx.includes("oc_download_name"), "staging downloads are not physical-file fail-closed attachments");
assert(stagingNginx.includes('X-Robots-Tag "noindex, nofollow"'), "staging candidate can be indexed");
assert(stagingPublisher.includes("check-staging-candidate.mjs"), "staging publisher bypasses the sealed candidate verifier");
assert(stagingPublisher.includes('OC_STAGING_APPLY:-') && stagingPublisher.includes("install-staging-candidate.sh"), "staging publisher lacks explicit apply or reviewed remote-install guards");
assert(stagingInstaller.includes('ROOT="${OC_STAGING_REMOTE_ROOT:-/var/www/contextoctopus-staging}"') && stagingInstaller.includes("sha256sum --strict"), "remote staging installer lacks an isolated root or byte verification");
assert(!`${stagingPublisher}\n${stagingInstaller}`.includes("npm run build") && !`${stagingPublisher}\n${stagingInstaller}`.includes("/var/www/contextoctopus/current"), "staging publisher rebuilds source or targets production");
assert(stagingWorkflow.includes("if: github.ref == 'refs/heads/master'") && stagingWorkflow.includes("getWorkflowRun")
  && stagingWorkflow.includes("needs: verify") && stagingWorkflow.includes("environment: oc-desktop-staging")
  && stagingWorkflow.includes('OC_PUBLIC_ACQUISITION_FULL: "1"'), "staging workflow lacks run provenance, preapproval verification or complete browser acquisition");
assert(stagingWorkflow.includes("OC_PUBLIC_RELEASE_DESCRIPTOR"), "staging acquisition is not pinned to the sealed candidate descriptor");

process.stdout.write("✓ ContextOctopus unified entry contract passed\n");
