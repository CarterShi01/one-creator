import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { renderDownloads } from "../src/download-view.js";
import { releasePresentation, signingPresentation, validateReleaseDescriptor } from "../src/release-contract.js";
import { transformReleaseHtml } from "../scripts/desktop-downloads.mjs";
import { renderDownloadRoutes, replaceDownloadRoutes } from "../scripts/sync-download-edge.mjs";

const current = JSON.parse(await readFile(new URL("../downloads/release.json", import.meta.url), "utf8"));
const pageTemplates = ["../index.html", "../start.html"];

function releaseFixture(channel) {
  const version = channel === "dev-preview" ? "1.0.0-dev.1"
    : channel === "release-candidate" ? "1.0.0-rc.1" : "1.0.0";
  return {
    ...structuredClone(current),
    version,
    channel,
    label: channel === "dev-preview" ? "DEV PREVIEW"
      : channel === "stable" ? "CURRENT RELEASE" : "RELEASE CANDIDATE",
    artifacts: current.artifacts.map((artifact) => ({
      ...artifact,
      filename: artifact.platform === "windows"
        ? `OC-${version}-win-x64.exe` : `OC-${version}-mac-${artifact.arch}.zip`,
      signing: channel === "dev-preview" ? "unsigned"
        : artifact.platform === "windows" ? "authenticode" : "developer-id-notarized",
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
  if (current.channel === "stable") assert.equal(presentation.sourceNoteHtml, "");
  else assert.match(presentation.sourceNoteHtml, new RegExp(`v${current.version.replaceAll(".", "\\.")}`));
});

test("release contract preserves the honest unsigned preview state", () => {
  assert.equal(validateReleaseDescriptor(preview), preview);
  const presentation = releasePresentation(preview);
  assert.equal(presentation.label, "DEV PREVIEW");
  assert.match(presentation.warningBody, /unsigned and not notarized/);
  assert.match(presentation.sourceNoteHtml, new RegExp(`Published v${preview.version.replaceAll(".", "\\.")}`));
  const html = transformReleaseHtml("%OC_RELEASE_LABEL% | %OC_RELEASE_START_STATUS% | %OC_RELEASE_SOURCE_NOTE%", preview);
  assert.match(html, /DEV PREVIEW/);
  assert.match(html, /not a stable release/);
  assert.doesNotMatch(html, /%OC_/);
});

for (const channel of ["release-candidate", "stable"]) {
  test(`${channel} requires and presents platform-specific signed artifacts`, async () => {
    const release = signedRelease(channel);
    assert.equal(validateReleaseDescriptor(release), release);
    const presentation = releasePresentation(release);
    assert.match(presentation.heroDetail, /signed/);
    assert.doesNotMatch(presentation.warningBody, /unsigned|disable system-wide/i);
    const catalog = { ...release, artifacts: release.artifacts.map((artifact) => ({
      ...artifact, available: true, url: `/downloads/oc/${release.version}/${artifact.filename}`,
    })) };
    const cards = renderDownloads(catalog);
    assert.match(cards, /Authenticode signed/);
    assert.match(cards, /Developer ID signed · notarized/);
    assert.doesNotMatch(cards, /Unsigned|DEV PREVIEW/);
    const html = transformReleaseHtml("%OC_RELEASE_LABEL% | %OC_RELEASE_WARNING_BODY% | %OC_RELEASE_PLAN_META%", release);
    assert.match(html, new RegExp(release.label));
    assert.doesNotMatch(html, /%OC_|unsigned/i);
    for (const template of pageTemplates) {
      const page = transformReleaseHtml(await readFile(new URL(template, import.meta.url), "utf8"), release);
      assert.match(page, new RegExp(release.label));
      assert.doesNotMatch(page, /%OC_RELEASE_|DEV PREVIEW|unsigned and not notarized/i);
    }
  });
}

test("release contract rejects channel, label, version and signer states that could mislead acquisition", () => {
  const stable = signedRelease();
  const invalid = [
    { ...stable, label: "DEV PREVIEW" },
    { ...stable, version: "1.0.0-rc.1" },
    { ...stable, artifacts: stable.artifacts.map((artifact, index) => index ? artifact : { ...artifact, signing: "unsigned" }) },
    { ...stable, artifacts: stable.artifacts.map((artifact, index) => index === 1 ? { ...artifact, signing: "authenticode" } : artifact) },
    { ...preview, artifacts: preview.artifacts.map((artifact, index) => index ? artifact : { ...artifact, signing: "authenticode" }) },
    { ...stable, artifacts: [stable.artifacts[1], stable.artifacts[0], stable.artifacts[2]] },
    { ...stable, releaseNotes: [] },
  ];
  for (const release of invalid) assert.throws(() => validateReleaseDescriptor(release));
  assert.throws(() => signingPresentation({ platform: "macos", signing: "authenticode" }));
});

test("exact edge routes are generated from the same signed release descriptor", () => {
  const release = signedRelease();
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
