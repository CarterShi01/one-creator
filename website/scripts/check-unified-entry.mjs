import { readFile, readdir, stat } from "node:fs/promises";
import { releasePresentation, signingPresentation, validateReleaseDescriptor } from "../src/release-contract.js";

const root = new URL("../", import.meta.url);

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const [index, start, privacy, sitemap, manifestSource, nginx, canonicalNginx, edgeBootstrap, serviceWorker, installer, rollback, deployer, cockpitInstaller, cockpitReleaser, appNginx, assetNames] = await Promise.all([
  readFile(new URL("dist/index.html", root), "utf8"),
  readFile(new URL("dist/start.html", root), "utf8"),
  readFile(new URL("dist/privacy.html", root), "utf8"),
  readFile(new URL("dist/sitemap.xml", root), "utf8"),
  readFile(new URL("dist/site.webmanifest", root), "utf8"),
  readFile(new URL("operations/contextoctopus.unified.nginx.conf", root), "utf8"),
  readFile(new URL("operations/contextoctopus.nginx.conf", root), "utf8"),
  readFile(new URL("operations/bootstrap-edge.sh", root), "utf8"),
  readFile(new URL("../cockpit/web-next/public/sw.js", root), "utf8"),
  readFile(new URL("operations/install-unified-entry.sh", root), "utf8"),
  readFile(new URL("operations/rollback-unified-entry.sh", root), "utf8"),
  readFile(new URL("operations/deploy-static.sh", root), "utf8"),
  readFile(new URL("../cockpit/operations/install-cockpit-next-nginx.sh", root), "utf8"),
  readFile(new URL("../cockpit/release-remote.sh", root), "utf8"),
  readFile(new URL("../cockpit/operations/oc-cockpit-next-app.conf", root), "utf8"),
  readdir(new URL("dist/assets/", root)),
]);

const homeAsset = assetNames.find((name) => /^home-.*\.js$/.test(name));
assert(homeAsset, "website build has no hashed home entry");
const homeScript = await readFile(new URL(`dist/assets/${homeAsset}`, root), "utf8");
const manifest = JSON.parse(manifestSource);
const edgeQueryKeys = nginx.match(/\(\^\|&\)\(([^)]+)\)=/)?.[1].split("|") ?? [];
const [stagingNginx, stagingPublisher, stagingInstaller, stagingWorkflow] = await Promise.all([
  readFile(new URL("operations/contextoctopus.staging.nginx.conf", root), "utf8"),
  readFile(new URL("operations/publish-staging-candidate.sh", root), "utf8"),
  readFile(new URL("operations/install-staging-candidate.sh", root), "utf8"),
  readFile(new URL("../.github/workflows/desktop-release-stage.yml", root), "utf8"),
]);

assert(index.includes('src="/contextoctopus/assets/'), "homepage assets are not isolated below /contextoctopus/");
assert(!index.includes("%VITE_SOCIAL_IMAGE_URL%"), "social image URL was not resolved at build time");
assert((index.match(/content="https:\/\/[^\"]+\/social-card\.png"/g) || []).length === 2, "homepage social cards do not use absolute fetchable URLs");
assert(index.includes("<style data-bundled-styles>"), "homepage stylesheet is not inlined");
assert(start.includes("<style data-bundled-styles>"), "get-started stylesheet is not inlined");
assert(privacy.includes("<style data-bundled-styles>"), "privacy stylesheet is not inlined");
assert(!index.includes('rel="stylesheet"'), "homepage retains a render-blocking stylesheet");
assert(!index.includes('rel="manifest"'), "public website competes with the Cockpit PWA manifest");
assert(!assetNames.some((name) => name.endsWith(".css")), "build retains a redundant stylesheet asset");
assert(!assetNames.some((name) => /^styles-.*\.js$/.test(name)), "build retains a stylesheet-only JavaScript chunk");
assert(index.includes('href="/account"'), "homepage has no secondary browser Account fallback");
assert(index.includes('href="#downloads"'), "homepage has no download-first primary action");
assert(!index.includes('href="/console') && !index.includes("create-cockpit"), "homepage retains the retired Console placement funnel");
assert(start.includes('href="/account"'), "legacy get-started document cannot reach Account recovery");
assert(start.includes('href="/#downloads"'), "legacy get-started document cannot reach public downloads");
assert(!index.includes('href="/cockpit"'), "public website guesses a private Workspace instead of asking for its endpoint");
assert(start.includes('name="robots" content="noindex"'), "transactional get-started page is indexable");
assert(start.includes('data-instance-form'), "get-started page cannot open an existing instance");
assert(index.includes('data-instance-form'), "homepage cannot directly open an existing Workspace");
assert(index.includes('<main id="main" tabindex="-1">'), "homepage skip link has no focusable target");
assert(privacy.includes('id="main" class="legal-main shell" tabindex="-1"'), "privacy skip link has no focusable target");
assert(index.includes("installed OC application"), "homepage has no recognizable installed OC window");
assert(index.includes('href="/privacy.html"'), "homepage privacy link is not canonical");
assert(!index.includes('href="https://oc.enjoyapier.cloud"'), "homepage retains a legacy absolute app action");
assert(!index.includes("github.com/CarterShi01/one-creator"), "homepage exposes the private source repository");
assert(!homeScript.includes("github.com/CarterShi01/one-creator"), "public bundle exposes the private source repository");
assert(!homeScript.includes("setInterval"), "homepage starts an unpausable automatic agent rotation");
const publicSessionIndex = homeScript.indexOf("/api/me");
assert(publicSessionIndex >= 0, "homepage does not check its public login-state projection first");
assert(homeScript.includes("authed"), "homepage ignores the public authenticated-state projection");
assert(!homeScript.includes("/api/home"), "homepage fetches protected Account management unnecessarily");
assert(index.includes("data-account-label"), "homepage has no secondary account-state label");
assert(homeScript.includes("My account"), "homepage does not reflect authenticated account status");
assert(!homeScript.includes("Open Console") && !homeScript.includes("Set up Workspace"), "authentication can replace the download CTA");
assert(index.includes("No sign-in to download"), "homepage gates acquisition on an account");
const catalog = JSON.parse(await readFile(new URL("dist/downloads/catalog.json", root), "utf8"));
validateReleaseDescriptor(catalog);
const releaseState = releasePresentation(catalog);
assert(index.includes(releaseState.label) && index.includes(releaseState.warningTitle) && index.includes(releaseState.warningBody), "homepage conceals the validated release state");
assert(start.includes(releaseState.startStatus), "legacy get-started page conceals the validated release state");
assert(!/%OC_(?:DESKTOP|RELEASE)_[A-Z_]+%/.test(index + start) && index.includes(`v${catalog.version}`), "website release state does not come from the validated download descriptor");
assert(catalog.artifacts.length === 3, "public catalog must name all three native platforms");
for (const artifact of catalog.artifacts) {
  const signature = signingPresentation(artifact);
  assert(index.includes(signature.compact) && index.includes(signature.detail), "native card conceals artifact signing status");
  if (artifact.available) {
    assert(artifact.url === `/downloads/oc/${catalog.version}/${artifact.filename}`, "native link is not a same-origin immutable file");
    const { size } = await stat(new URL(`dist${artifact.url}`, root));
    assert(size === artifact.size, "published native file has wrong size");
    assert(index.includes(`href="${artifact.url}"`), "verified native installer has no no-JavaScript link");
  } else {
    assert(artifact.url === null && ["artifact-missing", "artifact-invalid"].includes(artifact.unavailableReason), "missing installer is advertised as available");
  }
}
assert(!index.includes("mailto:"), "homepage advertises an unverified email route");
assert(!index.includes("infinite"), "homepage includes an unpausable automatic animation");
assert(!privacy.includes("mailto:"), "privacy notice advertises an unverified email route");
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
assert(nginx.includes('return 308 "/#downloads";'), "legacy get-started route does not enter public download guidance");
assert(nginx.includes("location = /account {") && nginx.includes("location = /desktop-auth {"), "public edge does not route account/native approval to the application");
assert(appNginx.includes("location /api/ {") && appNginx.includes("proxy_pass http://127.0.0.1:18787;"), "native-auth API no longer reaches the isolated Official Home authority");
assert(!appNginx.includes("proxy_pass http://127.0.0.1:8787;"), "Official Home still collides with the private OC Edge port");
assert(!nginx.includes("location /api/native-auth/"), "website overrides the existing Panel API authority");
assert(nginx.includes("location = /downloads/catalog.json {") && nginx.includes("location ^~ /downloads/ {"), "public download namespace has no catalog or fail-closed fallback");
for (const artifact of catalog.artifacts) {
  const url = `/downloads/oc/${catalog.version}/${artifact.filename}`;
  assert(nginx.includes(`location = ${url} {`) && nginx.includes(`alias /var/www/contextoctopus/current${url};`), "native installer has no exact static public route");
  assert(nginx.includes(`filename="${artifact.filename}"`), "native download is not an attachment");
}
assert(nginx.includes("try_files /index.html =404;"), "public root has no fail-closed website document");
assert(nginx.includes("omnigent_auth"), "provider completion compatibility is missing");
assert(nginx.includes("location ^~ /contextoctopus/assets/"), "website asset namespace is missing");
assert(nginx.includes("location = /contextoctopus/site.webmanifest"), "website manifest has no exact route");
assert(nginx.includes("default_type application/manifest+json"), "website manifest has no standard media type");
assert(nginx.includes("style-src 'self' 'unsafe-inline'"), "website CSP does not allow the bundled inline stylesheet");
assert((nginx.match(/add_header Content-Security-Policy/g) || []).length >= 4, "compatibility documents do not retain the website CSP");
assert((nginx.match(/add_header Strict-Transport-Security/g) || []).length >= 6, "website routes do not consistently establish HSTS");
assert(canonicalNginx.includes("include /etc/nginx/snippets/oc-cockpit-next-app.conf;"), "canonical host does not include Cockpit");
assert(canonicalNginx.includes("include /etc/nginx/snippets/contextoctopus-unified.conf;"), "canonical host does not include the public entry");
assert(!canonicalNginx.includes("location /assets/"), "canonical host reintroduces the website/Cockpit asset collision");
assert(edgeBootstrap.includes('"$HERE/contextoctopus.unified.nginx.conf"'), "canonical bootstrap does not publish the unified route contract");
assert(edgeBootstrap.includes("https://contextoctopus.com/account") && edgeBootstrap.includes("https://contextoctopus.com/desktop-auth"), "canonical bootstrap does not smoke Account and native sign-in");
assert(edgeBootstrap.includes("?v=map&kind=projects"), "canonical bootstrap does not smoke a historical deep link");
assert(edgeQueryKeys.length > 50, "unified edge query allowlist was not parsed");
assert(edgeQueryKeys.every((key) => serviceWorker.includes(`"${key}"`)), `service worker and unified edge disagree on application-root query keys: ${edgeQueryKeys.filter((key) => !serviceWorker.includes(`"${key}"`)).join(", ")}`);
assert(installer.includes("oc-cockpit.pre-contextoctopus-unified"), "installer has no exact pre-change backup");
assert(installer.includes("contextoctopus-unified.last-good.conf"), "installer does not snapshot the immediate last-known-good route snippet");
assert(installer.includes("oc-cockpit-desktop-map.conf") && installer.includes("DESKTOP_MAP_INCLUDE"), "installer does not install the HTTP document map required by the unified route");
assert(installer.includes("/rollback/site") && installer.includes("/rollback/snippet") && installer.includes("/rollback/desktop-map"), "installer cannot restore the exact pre-attempt Nginx state");
assert(installer.includes("/usr/sbin/nginx -t"), "installer does not validate Nginx before reload");
assert(rollback.includes("oc-cockpit.pre-contextoctopus-unified"), "rollback does not restore the exact backup");
assert(rollback.includes("contextoctopus-unified.last-good.conf"), "rollback cannot restore the immediate last-known-good route snippet");
assert(deployer.includes("test -f dist/start.html"), "website deployer does not require the get-started artifact");
assert(stagingNginx.includes("root /var/www/contextoctopus-staging/current;"), "staging edge does not use its isolated document root");
assert(!stagingNginx.includes("/var/www/contextoctopus/current"), "staging edge can read the production website root");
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
assert(cockpitInstaller.includes("contextoctopus-unified.conf"), "Cockpit release drops the unified public entry");
assert(cockpitInstaller.includes("/var/www/contextoctopus/current/index.html"), "Cockpit release does not require a published website before composing it");
assert(cockpitReleaser.includes("public root is not the ContextOctopus website"), "Cockpit release does not smoke the public website");
assert(cockpitReleaser.includes("curl -fsS https://oc.enjoyapier.cloud/console"), "Cockpit asset smoke is not scoped to /console");

process.stdout.write("✓ ContextOctopus unified entry contract passed\n");
