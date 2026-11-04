import { readFile, readdir } from "node:fs/promises";

const root = new URL("../", import.meta.url);

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const [index, start, privacy, sitemap, manifestSource, nginx, canonicalNginx, edgeBootstrap, serviceWorker, installer, rollback, deployer, cockpitInstaller, cockpitReleaser, assetNames] = await Promise.all([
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
  readdir(new URL("dist/assets/", root)),
]);

const homeAsset = assetNames.find((name) => /^home-.*\.js$/.test(name));
assert(homeAsset, "website build has no hashed home entry");
const homeScript = await readFile(new URL(`dist/assets/${homeAsset}`, root), "utf8");
const manifest = JSON.parse(manifestSource);
const edgeQueryKeys = nginx.match(/\(\^\|&\)\(([^)]+)\)=/)?.[1].split("|") ?? [];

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
assert(index.includes('href="/console"'), "homepage has no no-JavaScript Console sign-in action");
assert(index.includes('href="/console?intent=create-cockpit"'), "homepage has no account-first get-started action");
assert(index.includes('>Sign in</a>'), "homepage does not name the returning-user intent");
assert(start.includes('href="/console"'), "legacy get-started document cannot reach Console sign in");
assert(!index.includes('href="/cockpit"'), "public website bypasses Console and enters a private Cockpit directly");
assert(start.includes('href="/cockpit"'), "legacy get-started document cannot reach the invited private Cockpit");
assert(start.includes('name="robots" content="noindex"'), "transactional get-started page is indexable");
assert(start.includes('data-instance-form'), "get-started page cannot open an existing instance");
assert(index.includes('<main id="main" tabindex="-1">'), "homepage skip link has no focusable target");
assert(privacy.includes('id="main" class="legal-main shell" tabindex="-1"'), "privacy skip link has no focusable target");
assert(index.includes('>Explore in Console'), "homepage Expert Teams story has no Console continuation");
assert(index.includes('href="/privacy.html"'), "homepage privacy link is not canonical");
assert(!index.includes('href="https://oc.enjoyapier.cloud"'), "homepage retains a legacy absolute app action");
assert(!index.includes("github.com/CarterShi01/one-creator"), "homepage exposes the private source repository");
assert(!homeScript.includes("github.com/CarterShi01/one-creator"), "public bundle exposes the private source repository");
assert(!homeScript.includes("setInterval"), "homepage starts an unpausable automatic agent rotation");
const publicSessionIndex = homeScript.indexOf("/api/me");
const protectedHomeIndex = homeScript.indexOf("/api/home");
assert(publicSessionIndex >= 0, "homepage does not check its public login-state projection first");
assert(homeScript.includes("authed"), "homepage ignores the public authenticated-state projection");
assert(protectedHomeIndex > publicSessionIndex, "homepage can query protected Account state before public login state");
assert(index.includes("data-account-menu"), "homepage has no authenticated Account menu");
assert(index.includes("data-console-account-link"), "homepage has no authenticated Console handoff");
assert(homeScript.includes("account menu"), "homepage Account affordance has no accessible identity name");
assert(homeScript.includes("Open Console"), "homepage cannot continue an existing Account into Console");
assert(homeScript.includes("Set up Workspace"), "homepage cannot continue an Account without a Workspace");
assert(index.includes("You choose where Workspace runs"), "homepage does not explain the private deployment choice");
assert(!index.includes("mailto:"), "homepage advertises an unverified email route");
assert(!index.includes("infinite"), "homepage includes an unpausable automatic animation");
assert(!privacy.includes("mailto:"), "privacy notice advertises an unverified email route");
assert(privacy.includes('name="robots" content="noindex"'), "privacy indexing policy changed unexpectedly");
assert(!sitemap.includes("privacy.html"), "noindex privacy notice remains in the sitemap");
assert(!homeScript.includes("bootstrap") && !homeScript.includes("reset"), "homepage retains a legacy credential route");
assert(privacy.includes('href="/"'), "privacy page does not return to the public root");
assert(manifest.start_url === "/", "website manifest does not return to the public product entry");
assert(manifest.icons?.every((icon) => !icon.src.startsWith("/")), "website manifest icons escape the active asset namespace");

assert(nginx.includes("location = / {"), "unified edge does not own the exact public root");
assert(nginx.includes("location = /app {"), "unified edge does not retire the legacy application route");
assert(nginx.includes("return 308 /console$is_args$args;"), "legacy application route does not preserve query state into Console");
assert(nginx.includes("location = /start {"), "unified edge does not own the legacy get-started route");
assert(nginx.includes("return 308 /console?intent=create-cockpit;"), "legacy get-started route does not enter account-first Console setup");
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
assert(edgeBootstrap.includes("https://contextoctopus.com/console"), "canonical bootstrap does not smoke the Console entry");
assert(edgeBootstrap.includes("?v=map&kind=projects"), "canonical bootstrap does not smoke a historical deep link");
assert(edgeQueryKeys.length > 50, "unified edge query allowlist was not parsed");
assert(edgeQueryKeys.every((key) => serviceWorker.includes(`"${key}"`)), "service worker and unified edge disagree on application-root query keys");
assert(installer.includes("oc-cockpit.pre-contextoctopus-unified"), "installer has no exact pre-change backup");
assert(installer.includes("contextoctopus-unified.last-good.conf"), "installer does not snapshot the immediate last-known-good route snippet");
assert(installer.includes("/usr/sbin/nginx -t"), "installer does not validate Nginx before reload");
assert(rollback.includes("oc-cockpit.pre-contextoctopus-unified"), "rollback does not restore the exact backup");
assert(rollback.includes("contextoctopus-unified.last-good.conf"), "rollback cannot restore the immediate last-known-good route snippet");
assert(deployer.includes("test -f dist/start.html"), "website deployer does not require the get-started artifact");
assert(cockpitInstaller.includes("contextoctopus-unified.conf"), "Cockpit release drops the unified public entry");
assert(cockpitInstaller.includes("/var/www/contextoctopus/current/index.html"), "Cockpit release does not require a published website before composing it");
assert(cockpitReleaser.includes("public root is not the ContextOctopus website"), "Cockpit release does not smoke the public website");
assert(cockpitReleaser.includes("curl -fsS https://oc.enjoyapier.cloud/console"), "Cockpit asset smoke is not scoped to /console");

process.stdout.write("✓ ContextOctopus unified entry contract passed\n");
