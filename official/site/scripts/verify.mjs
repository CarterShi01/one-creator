import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const env = { ...process.env, VITE_BASE_PATH: "/contextoctopus/",
  VITE_SOCIAL_IMAGE_URL: "https://contextoctopus.com/social-card.png" };
for (const args of [
  ["node_modules/vite/bin/vite.js", "build"],
  ["--test", "tests/downloads.test.mjs", "tests/entry.test.mjs", "tests/owned-native-handoff.test.mjs", "tests/public-acquisition.test.mjs", "tests/release-contract.test.mjs", "tests/release-candidate.test.mjs", "tests/release-candidate-publication.test.mjs", "tests/server-install.test.mjs"],
  ["scripts/sync-download-edge.mjs", "--check"],
  ["scripts/check-unified-entry.mjs"],
  ["../../tools/verify-contextoctopus-visual-contract.mjs"],
]) {
  const result = spawnSync(process.execPath, args, { cwd: root, env, stdio: "inherit" });
  if (result.status !== 0) process.exit(result.status ?? 1);
}
