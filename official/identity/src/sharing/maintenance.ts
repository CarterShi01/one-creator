import { isAbsolute } from "node:path";
import { FileSharingRepository } from "./file-store.js";

try {
  const args = process.argv.slice(2);
  if (args.length > 1 || (args.length === 1 && args[0] !== "--dry-run" && args[0] !== "--confirm")) {
    throw new Error("Usage: node dist\\src\\sharing\\maintenance.js [--dry-run|--confirm]");
  }
  const directory = process.env.OC_SHARING_STATE_DIR ?? "";
  const key = process.env.OC_SHARING_MASTER_KEY_B64 ?? "";
  if (!isAbsolute(directory)) throw new Error("OC_SHARING_STATE_DIR must be an existing absolute sharing directory");
  const repository = new FileSharingRepository(directory, key, {
    initialize: false, recoverUncommitted: false,
  });
  process.stdout.write(`${JSON.stringify(repository.maintainPackages(args[0] === "--confirm"))}\n`);
} catch (error) {
  process.stderr.write(`sharing maintenance: ${error instanceof Error ? error.message : "failed"}\n`);
  process.exitCode = 1;
}
