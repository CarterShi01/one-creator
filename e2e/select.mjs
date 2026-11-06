import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { validateInventory } from "./validate-inventory.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const manifest = JSON.parse(readFileSync(resolve(root, "e2e/coverage-manifest.json"), "utf8"));
validateInventory(manifest);
const [profile = "regression", value = "", mode = process.env.OC_E2E_MODE ?? "contract"] = process.argv.slice(2);

if (!new Set(["contract", "full"]).has(mode)) throw new Error(`unknown E2E mode: ${mode}`);
const eligible = (journey) => (journey.modes ?? ["contract"]).includes(mode);
const requireEligible = (journeys, description) => {
  if (!journeys.length) throw new Error(`${description} has no ${mode}-eligible Journey`);
};
const rejectRetired = (value, key) => {
  const retired = (manifest.retired_journeys ?? []).find((item) => key === "journey"
    ? item.id.toLowerCase() === value.toLowerCase()
    : item.cases.some((entry) => entry.id.toLowerCase() === value.toLowerCase()));
  if (retired) throw new Error(`${value.toUpperCase()}: retired-native / moved-independent; ${retired.archive} is provenance only, not runnable or passed coverage`);
};

function regex(values) {
  return values.length ? `(?:${values.join("|")})` : "@smoke";
}

function git(args) {
  try { return execFileSync("git", args, { cwd: root, encoding: "utf8" }).trim().split("\n").filter(Boolean); }
  catch { return []; }
}

function globMatches(pattern, path) {
  const source = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&").replaceAll("**", "§§").replaceAll("*", "[^/]*").replaceAll("§§", ".*");
  return new RegExp(`^${source}$`).test(path);
}

let selected;
if (profile === "regression") selected = "";
else if (profile === "smoke") selected = "@smoke";
else if (profile === "area") {
  if (!/^[a-z]+$/.test(value)) throw new Error("area selection requires a lowercase name");
  requireEligible(manifest.journeys.filter((item) => item.area === value && eligible(item)), `area ${value}`);
  selected = `@area:${value}`;
} else if (profile === "journey") {
  if (!/^J\d+$/i.test(value)) throw new Error("journey selection requires an id such as J03");
  rejectRetired(value, "journey");
  const target = manifest.journeys.filter((item) => item.id.toLowerCase() === value.toLowerCase() && eligible(item));
  requireEligible(target, `Journey ${value.toUpperCase()}`);
  selected = `@journey:${value.toLowerCase()}`;
} else if (profile === "case") {
  if (!/^C\d+$/i.test(value)) throw new Error("case selection requires an id such as C071");
  rejectRetired(value, "case");
  const target = manifest.journeys.filter((item) => item.cases.some((candidate) => candidate.id.toLowerCase() === value.toLowerCase()) && eligible(item));
  requireEligible(target, `Case ${value.toUpperCase()}`);
  selected = `@case:${value.toLowerCase()}`;
} else if (profile === "affected") {
  const base = process.env.OC_E2E_BASE_REF ?? "origin/master";
  const changed = new Set([
    ...git(["diff", "--name-only", `${base}...HEAD`]),
    ...git(["diff", "--name-only"]),
    ...git(["diff", "--name-only", "--cached"]),
    ...git(["ls-files", "--others", "--exclude-standard"]),
  ]);
  const ids = manifest.journeys.filter((item) => eligible(item) && item.paths.some((pattern) => [...changed].some((path) => globMatches(pattern, path)))).map((item) => `@journey:${item.id.toLowerCase()}`);
  selected = regex(ids);
  process.stderr.write(`[system-e2e] affected by ${changed.size} changed path(s): ${ids.length ? ids.join(", ") : "smoke fallback"}\n`);
} else throw new Error(`unknown selection profile: ${profile}`);

process.stdout.write(selected
  ? `(?=.*${selected})(?=.*@mode:${mode})`
  : `@mode:${mode}`);
