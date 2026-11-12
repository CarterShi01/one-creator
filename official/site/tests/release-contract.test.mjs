import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { expandBilingual } from "../src/bilingual.js";
import { renderDownloads } from "../src/download-view.js";
import { releasePresentation, signingPresentation, validateReleaseDescriptor } from "../src/release-contract.js";
import { transformReleaseHtml } from "../scripts/desktop-downloads.mjs";
import { renderDownloadRoutes, replaceDownloadRoutes } from "../scripts/sync-download-edge.mjs";

const current = JSON.parse(await readFile(new URL("../downloads/release.json", import.meta.url), "utf8"));
const pageTemplates = ["../index.html"];

function releaseFixture(channel, scope = "windows-first") {
  const version = channel === "dev-preview" ? "1.0.0-dev.1"
    : channel === "release-candidate" ? "1.0.0-rc.1" : "1.0.0";
  const targets = scope === "windows-first" ? [["windows", "x64"]]
    : [["windows", "x64"], ["macos", "arm64"], ["macos", "x64"]];
  return {
    ...structuredClone(current),
    version,
    scope,
    channel,
    label: channel === "dev-preview" ? "DEV PREVIEW"
      : channel === "stable" ? "CURRENT RELEASE" : "RELEASE CANDIDATE",
    artifacts: targets.map(([platform, arch]) => ({
      ...current.artifacts[0], platform, arch,
      filename: platform === "windows"
        ? `OC-${version}-win-x64.exe` : `OC-${version}-mac-${arch}.zip`,
      contentType: platform === "windows" ? "application/vnd.microsoft.portable-executable" : "application/zip",
      signing: channel === "dev-preview" ? "unsigned"
        : platform === "windows" ? "authenticode" : "developer-id-notarized",
      available: false,
    })),
  };
}

const preview = releaseFixture("dev-preview");
const signedRelease = (channel = "stable") => releaseFixture(channel);

test("the active descriptor matches its declared presentation and signing state", () => {
  assert.equal(validateReleaseDescriptor(current), current);
  const presentation = releasePresentation(current);
  assert.equal(presentation.label, current.label);
  assert.equal(current.artifacts.every((artifact) => artifact.signing === "unsigned"), current.channel === "dev-preview");
  assert.equal(presentation.signed, current.channel !== "dev-preview");
});

test("an unsigned preview says so in plain words, in both languages", () => {
  assert.equal(validateReleaseDescriptor(preview), preview);
  const presentation = releasePresentation(preview);
  assert.equal(presentation.label, "DEV PREVIEW");
  assert.match(presentation.note.en, /not signed yet/);
  assert.match(presentation.note.zh, /尚未签名/);
  assert.match(presentation.question.a.en, /do not turn off your computer's protection/);
  const html = transformReleaseHtml("%OC_RELEASE_BADGE% | v%OC_DESKTOP_VERSION% | %OC_RELEASE_QUESTION%", preview);
  assert.match(html, /Early preview/);
  assert.match(html, /早期预览版/);
  assert.match(html, /data-release-question/);
  assert(html.includes(`v${preview.version}`));
  assert.doesNotMatch(html, /%OC_/);
  assert.throws(() => transformReleaseHtml("%OC_RELEASE_UNKNOWN%", preview));
  const catalog = { ...preview, artifacts: preview.artifacts.map((artifact) => ({ ...artifact, available: false, url: null, unavailableReason: "artifact-missing" })) };
  assert.match(renderDownloads(catalog), /not signed yet/);
});

for (const channel of ["release-candidate", "stable"]) {
  test(`${channel} requires and presents platform-specific signed artifacts`, async () => {
    const release = releaseFixture(channel, "all-desktop");
    assert.equal(validateReleaseDescriptor(release), release);
    const presentation = releasePresentation(release);
    assert.equal(presentation.signed, true);
    assert.equal(presentation.question, null);
    assert.doesNotMatch(presentation.note.en, /not signed|warning/i);
    const catalog = { ...release, artifacts: release.artifacts.map((artifact) => ({
      ...artifact, available: true, url: `/downloads/oc/${release.version}/${artifact.filename}`,
    })) };
    const cards = renderDownloads(catalog);
    assert.match(cards, /Authenticode signed/);
    assert.match(cards, /Developer ID signed and notarized/);
    assert.doesNotMatch(cards, /Unsigned|not signed|Early preview/);
    for (const template of pageTemplates) {
      const page = transformReleaseHtml(expandBilingual(await readFile(new URL(template, import.meta.url), "utf8")), release);
      assert.doesNotMatch(page, /%OC_|Early preview|not signed|data-release-question/i);
      assert(page.includes(`v${release.version}`));
    }
  });
}

test("release contract rejects channel, label, version and signer states that could mislead acquisition", () => {
  const stable = releaseFixture("stable", "all-desktop");
  const invalid = [
    { ...stable, label: "DEV PREVIEW" },
    { ...stable, version: "1.0.0-rc.1" },
    { ...stable, artifacts: stable.artifacts.map((artifact, index) => index ? artifact : { ...artifact, signing: "unsigned" }) },
    { ...stable, artifacts: stable.artifacts.map((artifact, index) => index === 1 ? { ...artifact, signing: "authenticode" } : artifact) },
    { ...preview, artifacts: preview.artifacts.map((artifact, index) => index ? artifact : { ...artifact, signing: "authenticode" }) },
    { ...stable, artifacts: [stable.artifacts[1], stable.artifacts[0], stable.artifacts[2]] },
    { ...stable, scope: "windows-first" },
    { ...stable, releaseNotes: [] },
  ];
  for (const release of invalid) assert.throws(() => validateReleaseDescriptor(release));
  assert.throws(() => signingPresentation({ platform: "macos", signing: "authenticode" }));
});

test("release contract fails closed on installer size, digest and content type changes", () => {
  for (const artifact of [
    { ...preview.artifacts[0], size: 0 },
    { ...preview.artifacts[0], sha256: "0".repeat(63) },
    { ...preview.artifacts[0], contentType: "application/octet-stream" },
  ]) {
    assert.throws(() => validateReleaseDescriptor({ ...preview, artifacts: [artifact] }));
  }
});

test("Windows-first releases make the frozen Mac targets explicit without requiring Mac bytes", () => {
  const release = signedRelease();
  assert.equal(validateReleaseDescriptor(release), release);
  const catalog = { ...release, artifacts: release.artifacts.map((artifact) => ({
    ...artifact, available: true, url: `/downloads/oc/${release.version}/${artifact.filename}`,
  })) };
  const html = renderDownloads(catalog);
  assert.equal((html.match(/data-native-download/g) || []).length, 1);
  assert.equal((html.match(/Frozen while Windows is completed/g) || []).length, 2);
});

test("exact edge routes are generated from the same signed release descriptor", () => {
  const release = {
    ...signedRelease(),
    artifacts: signedRelease().artifacts.map((artifact) => ({ ...artifact, available: true })),
  };
  const rendered = renderDownloadRoutes(release);
  for (const artifact of release.artifacts) {
    assert.match(rendered, new RegExp(`/downloads/oc/${release.version.replaceAll(".", "\\.")}/${artifact.filename.replaceAll(".", "\\.")}`));
    assert.match(rendered, new RegExp(`default_type ${artifact.contentType.replace("+", "\\+")}`));
    assert.match(rendered, new RegExp(`filename="${artifact.filename.replaceAll(".", "\\.")}"`));
  }
  assert.doesNotMatch(rendered, new RegExp(preview.version.replaceAll(".", "\\.")));
  const source = `before\n# BEGIN OC GENERATED DOWNLOAD ROUTES\nstale\n# END OC GENERATED DOWNLOAD ROUTES\nafter\n`;
  assert.equal(replaceDownloadRoutes(source, rendered), `before\n${rendered}\nafter\n`);
  assert.throws(() => replaceDownloadRoutes("no markers", rendered));
});

test("held artifacts never acquire an edge byte route", () => {
  const held = signedRelease();
  const rendered = renderDownloadRoutes(held);
  assert.equal(rendered, "# BEGIN OC GENERATED DOWNLOAD ROUTES\n\n# END OC GENERATED DOWNLOAD ROUTES");
  for (const artifact of held.artifacts) {
    assert.doesNotMatch(rendered, new RegExp(artifact.filename.replaceAll(".", "\\.")));
  }
});
