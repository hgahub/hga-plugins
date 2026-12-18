// Explicit fallback. Rebuild from the current checkout, never from cached HTTP responses.
import { prepare } from "./prepare.mjs";
import { queryV1 } from "./query.mjs";

const path = process.argv[2];
if (process.argv.length !== 3 || !path.startsWith("/v1/") || path.length > 480 || path.includes("#")) {
  console.error("Expected one public /v1/ path with optional filters.");
  process.exitCode = 2;
} else {
  try {
    const snapshot = prepare();
    const day = new Date().toISOString().slice(0, 10);
    const { status, ...result } = queryV1(new URL(path, "https://offline.invalid"), snapshot, day);
    console.log(JSON.stringify({ schema: 1, ...result }, null, 2));
    if (status) process.exitCode = 2;
  } catch {
    console.error("Offline evidence unavailable.");
    process.exitCode = 1;
  }
}
