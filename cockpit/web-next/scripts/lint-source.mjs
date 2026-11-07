import { spawnSync } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const web = fileURLToPath(new URL("..", import.meta.url));
const result = spawnSync(process.execPath, [
  resolve(web, "node_modules/oxlint/bin/oxlint"),
  "--config", "web-next/.oxlintrc.json",
  "web-next/src", "web-next/.storybook", "workspace/src", "desktop/src",
  "web-next/ui-contract", "web-next/e2e-system", "web-next/scripts", "workspace/scripts", "desktop/scripts",
], { cwd: resolve(web, ".."), stdio: "inherit" });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
