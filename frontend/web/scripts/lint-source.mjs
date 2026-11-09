import { spawnSync } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const web = fileURLToPath(new URL("..", import.meta.url));
const result = spawnSync(process.execPath, [
  resolve(web, "node_modules/oxlint/bin/oxlint"),
  "--config", "web/.oxlintrc.json",
  "web/src", "web/.storybook", "workspace/src",
  "web/ui-contract", "web/e2e-system", "web/scripts", "workspace/scripts",
], { cwd: resolve(web, ".."), stdio: "inherit" });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
