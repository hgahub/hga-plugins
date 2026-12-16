// Compare the measured aggregate with the public data, never print child output on failure.
import { spawnSync } from "node:child_process";
import { isDeepStrictEqual } from "node:util";
import { fileURLToPath } from "node:url";
import { maskingResults } from "./public/catalogue.mjs";

const script = fileURLToPath(new URL("./reproduce_masking.py", import.meta.url));
const args = process.argv.slice(2);
if (args.length !== 2) throw new Error("Provide the 1.0.1 and 1.0.2 Desktop ZIPs, in order.");
const result = spawnSync("python3", ["-I", script, ...args], { encoding: "utf8", timeout: 120000 });
if (result.status !== 0) throw new Error("Desktop ZIP verification or reproduction failed.");
let measured;
try {
  measured = JSON.parse(result.stdout);
} catch {
  throw new Error("Invalid reproduction output.");
}
if (!isDeepStrictEqual(measured, maskingResults)) throw new Error("Published results differ from the measurements.");
console.log("Both Desktop digests and all masking counts match the catalogue.");
