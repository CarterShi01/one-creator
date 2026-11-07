const VERSION = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?$/;
const SHA256 = /^[a-f0-9]{64}$/;

const channels = {
  "dev-preview": {
    label: "DEV PREVIEW",
    signed: false,
    heroDetail: (version) => `v${version} · unsigned`,
    warningTitle: "Developer preview, not a stable release.",
    warningBody: "These installers are unsigned and not notarized. Windows SmartScreen or macOS Gatekeeper may warn or block installation. Only proceed if you trust this preview and have verified the checksum; do not disable system-wide security protections.",
    sourceNote: (version) => `Published v${version} installers predate the Agent-led setup described below and may show older setup controls. The updated flow is in current source, not a newly published native download. A version-coherent build must be produced and verified on each native platform before publication; this page does not claim that current source is already available.`,
    flowNote: "Current source flow. The published preview above can still have an older native setup UI; its download version and availability are reported separately.",
    pricingTitle: "Try the preview.<br />Keep control.",
    pricingIntro: "The OC developer preview is available without a download fee. Your hosting and agent-provider costs remain yours.",
    planLabel: "DEVELOPER PREVIEW",
    planHeading: "No payment to download.",
    planBody: 'Plan and component settings live in the application, with <a href="/account" data-account-link>Account</a> as a browser fallback. Preview billing is not a real payment.',
    planMeta: (version) => `Unsigned · v${version} · not a stable release`,
    supportBody: 'Read the <a href="/handbook/">documentation</a> for setup and recovery. Preview support uses your existing invitation channel. Account and subscription access remain available at <a href="/account" data-account-link>Account</a>, even without the application.',
    startStatus: (version) => `v${version} · unsigned DEV PREVIEW · not a stable release.`,
  },
  "release-candidate": {
    label: "RELEASE CANDIDATE",
    signed: true,
    heroDetail: (version) => `v${version} · signed candidate`,
    warningTitle: "Release candidate for validation.",
    warningBody: "The Windows installer is signed; the macOS apps are Developer ID signed and notarized. This candidate is not yet the general release. Verify the publisher and checksum, then use a clean test machine for installation.",
    sourceNote: (version) => `Release candidate v${version} is published for native acceptance. It must complete the Windows and macOS acquisition journeys before promotion; this label is not a stable-release claim.`,
    flowNote: "Candidate setup flow. Validate these steps from the signed public download through first use before promotion.",
    pricingTitle: "Validate the next release.<br />Keep control.",
    pricingIntro: "This signed candidate is available for release validation. Your hosting and agent-provider costs remain yours.",
    planLabel: "RELEASE CANDIDATE",
    planHeading: "Test the signed candidate.",
    planBody: 'Plan and component settings live in the application, with <a href="/account" data-account-link>Account</a> as a browser fallback. Candidate status does not imply general availability.',
    planMeta: (version) => `Signed · v${version} · release candidate`,
    supportBody: 'Read the <a href="/handbook/">documentation</a> for setup and recovery. Report candidate findings through the release-validation channel. Account and subscription access remain available at <a href="/account" data-account-link>Account</a>, even without the application.',
    startStatus: (version) => `v${version} · signed RELEASE CANDIDATE · validation only.`,
  },
  stable: {
    label: "CURRENT RELEASE",
    signed: true,
    heroDetail: (version) => `v${version} · signed`,
    warningTitle: "Signed current release.",
    warningBody: "The Windows installer is Authenticode signed; the macOS apps are Developer ID signed and notarized. Verify the publisher and checksum before installation. System security prompts should identify the published signer.",
    sourceNote: () => "",
    flowNote: "Released setup flow. The steps below describe the current signed application and keep Account, machine, MCP, and execution approvals separate.",
    pricingTitle: "Start with OC.<br />Keep control.",
    pricingIntro: "The current OC release is available without a separate download fee. Your hosting and agent-provider costs remain yours.",
    planLabel: "CURRENT RELEASE",
    planHeading: "Download the signed release.",
    planBody: 'Plan and component settings live in the application, with <a href="/account" data-account-link>Account</a> as a browser fallback. Download access does not require sign-in.',
    planMeta: (version) => `Signed · v${version} · current release`,
    supportBody: 'Read the <a href="/handbook/">documentation</a> for setup and recovery. Use the support channel published for your Account or release. Account and subscription access remain available at <a href="/account" data-account-link>Account</a>, even without the application.',
    startStatus: (version) => `v${version} · signed CURRENT RELEASE.`,
  },
};

const signing = {
  unsigned: {
    platform: null,
    compact: "Unsigned",
    detail: "Unsigned. Not signed or notarized.",
  },
  authenticode: {
    platform: "windows",
    compact: "Authenticode signed",
    detail: "Authenticode signed for Windows. Verify the publisher in the installer dialog.",
  },
  "developer-id-notarized": {
    platform: "macos",
    compact: "Developer ID signed · notarized",
    detail: "Developer ID signed and notarized by Apple. Verify the developer in the system prompt.",
  },
};

function invariant(condition, message) {
  if (!condition) throw new Error(message);
}

export function validateReleaseDescriptor(release) {
  invariant(release && typeof release === "object" && !Array.isArray(release), "Invalid OC desktop release descriptor");
  const channel = channels[release.channel];
  invariant(release.schemaVersion === 1 && release.product === "OC" && channel, "Invalid OC desktop release identity");
  invariant(release.label === channel.label, `Release label must be ${channel.label} for ${release.channel}`);
  invariant(typeof release.version === "string" && VERSION.test(release.version), "Invalid OC desktop release version");
  invariant(release.channel !== "stable" || !release.version.includes("-"), "Stable releases cannot use a prerelease version");
  invariant(Array.isArray(release.releaseNotes) && release.releaseNotes.length > 0 &&
    release.releaseNotes.every((note) => typeof note === "string" && note.trim()), "Invalid OC desktop release notes");
  invariant(Array.isArray(release.artifacts) && release.artifacts.length === 3, "OC release must contain exactly three native artifacts");

  const targets = [["windows", "x64"], ["macos", "arm64"], ["macos", "x64"]];
  release.artifacts.forEach((artifact, index) => {
    const [platform, arch] = targets[index];
    invariant(artifact && artifact.platform === platform && artifact.arch === arch, "OC release artifact order or target is invalid");
    const extension = artifact.filename?.split(".").pop();
    invariant(platform === "windows" ? extension === "exe" : ["zip", "dmg"].includes(extension), "OC release artifact extension is invalid");
    const expected = platform === "windows"
      ? `OC-${release.version}-win-x64.exe`
      : `OC-${release.version}-mac-${arch}.${extension}`;
    invariant(artifact.filename === expected && /^[A-Za-z0-9.-]+\.(exe|dmg|zip)$/.test(artifact.filename), "Unsafe OC desktop artifact filename");
    invariant(Number.isSafeInteger(artifact.size) && artifact.size > 0 && SHA256.test(artifact.sha256), "Invalid OC desktop artifact integrity metadata");
    const expectedType = platform === "windows" ? "application/vnd.microsoft.portable-executable"
      : extension === "zip" ? "application/zip" : "application/x-apple-diskimage";
    invariant(artifact.contentType === expectedType, "Invalid OC desktop artifact content type");
    const signingState = signing[artifact.signing];
    invariant(signingState && (!signingState.platform || signingState.platform === platform), "Invalid OC desktop artifact signing state");
    invariant(channel.signed ? artifact.signing !== "unsigned" : artifact.signing === "unsigned",
      `${release.channel} artifact signing does not match its release status`);
  });
  return release;
}

export function signingPresentation(artifact) {
  const value = signing[artifact?.signing];
  invariant(value && (!value.platform || value.platform === artifact.platform), "Unknown artifact signing state");
  return value;
}

export function releasePresentation(release) {
  validateReleaseDescriptor(release);
  const value = channels[release.channel];
  return {
    label: value.label,
    heroDetail: value.heroDetail(release.version),
    warningTitle: value.warningTitle,
    warningBody: value.warningBody,
    sourceNoteHtml: value.sourceNote(release.version)
      ? `<p class="setup-note" data-source-release-note>${value.sourceNote(release.version)}</p>` : "",
    flowNote: value.flowNote,
    pricingTitleHtml: value.pricingTitle,
    pricingIntro: value.pricingIntro,
    planLabel: value.planLabel,
    planHeading: value.planHeading,
    planBodyHtml: value.planBody,
    planMeta: value.planMeta(release.version),
    supportBodyHtml: value.supportBody,
    startStatus: value.startStatus(release.version),
  };
}
