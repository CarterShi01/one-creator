import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
export { architectureViolations } from "../../workspace/scripts/check-architecture.mjs";
import { architectureViolations } from "../../workspace/scripts/check-architecture.mjs";

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const violations = await architectureViolations();
  if (violations.length) {
    process.stderr.write(`${violations.map((item) => `✗ ${item}`).join("\n")}\n`);
    process.exitCode = 1;
  } else {
    process.stdout.write("✓ Cockpit client-first architecture boundary passed\n");
  }
}
