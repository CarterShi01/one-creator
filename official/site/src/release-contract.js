const VERSION = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?$/;
const SHA256 = /^[a-f0-9]{64}$/;
export const desktopScopes = {
  "windows-first": [["windows", "x64"]],
  "all-desktop": [["windows", "x64"], ["macos", "arm64"], ["macos", "x64"]],
};

// What each release channel means to a person who is about to install OC.
// Plain words, in both languages; the page shows exactly one of these states.
const channels = {
  "dev-preview": {
    label: "DEV PREVIEW",
    signed: false,
    badge: { en: "Early preview", zh: "早期预览版" },
    note: {
      en: "This early preview is not signed yet, so your computer may show a security warning the first time you open it.",
      zh: "早期预览版尚未签名，第一次打开时电脑可能会弹出安全提示。",
    },
    question: {
      q: { en: "Why does my computer warn me when I install OC?", zh: "为什么安装 OC 时电脑会弹出安全提示？" },
      a: {
        en: "OC is in early preview and its installers are not signed yet. Windows and macOS warn about any app that is not signed. If you would rather wait, the signed release is on its way. Please do not turn off your computer's protection for it.",
        zh: "OC 目前是早期预览版，安装包还没有签名。Windows 和 macOS 会对所有未签名的应用给出提示。如果你想等一等，签名的正式版很快就会发布。请不要为此关闭电脑的安全保护。",
      },
    },
  },
  "release-candidate": {
    label: "RELEASE CANDIDATE",
    signed: true,
    badge: { en: "Release candidate", zh: "候选发布版" },
    note: {
      en: "This is a signed test version for final checks before the release.",
      zh: "这是正式发布前用于最后检查的签名测试版。",
    },
    question: null,
  },
  stable: {
    label: "CURRENT RELEASE",
    signed: true,
    badge: { en: "Latest version", zh: "最新版本" },
    note: {
      en: "Each available installer is signed. Your computer shows our name when you install.",
      zh: "当前提供的安装包均已签名，安装时电脑会显示我们的名称。",
    },
    question: null,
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
  const targets = desktopScopes[release.scope];
  invariant(release.schemaVersion === 2 && release.product === "OC" && channel && targets,
    "Invalid OC desktop release identity");
  invariant(release.label === channel.label, `Release label must be ${channel.label} for ${release.channel}`);
  invariant(typeof release.version === "string" && VERSION.test(release.version), "Invalid OC desktop release version");
  invariant(release.channel !== "stable" || !release.version.includes("-"), "Stable releases cannot use a prerelease version");
  invariant(Array.isArray(release.releaseNotes) && release.releaseNotes.length > 0 &&
    release.releaseNotes.every((note) => typeof note === "string" && note.trim()), "Invalid OC desktop release notes");
  invariant(Array.isArray(release.artifacts) && release.artifacts.length === targets.length,
    `OC ${release.scope} release has the wrong native artifact set`);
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
  return { label: value.label, signed: value.signed, badge: value.badge, note: value.note, question: value.question };
}
