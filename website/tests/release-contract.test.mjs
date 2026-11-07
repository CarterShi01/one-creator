import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { renderDownloads } from "../src/download-view.js";
import { releasePresentation, signingPresentation, validateReleaseDescriptor } from "../src/release-contract.js";
import { transformReleaseHtml } from "../scripts/desktop-downloads.mjs";
import { renderDownloadRoutes, replaceDownloadRoutes } from "../scripts/sync-download-edge.mjs";

const preview = JSON.parse(await readFile(new URL("../downloads/release.json", import.meta.url), "utf8"));
const pageTemplates = ["../index.html", "../start.html"];

function signedRelease(channel = "stable") {
  const version = channel === "release-candidate" ? "1.0.0-rc.1" : "1.0.0";
  return {
    ...structuredClone(preview),
    version,
    channel,
    label: channel === "stable" ? "CURRENT RELEASE" : "RELEASE CANDIDATE",
    artifacts: preview.artifacts.map((artifact) => ({
      ...artifact,
      filename: artifact.platform === "windows"
        ? `OC-${version}-win-x64.exe` : `OC-${version}-mac-${artifact.arch}.zip`,
      signing: artifact.platform === "windows" ? "authenticode" : "developer-id-notarized",
    })),
  };
}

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
