import { rmSync, writeFileSync } from "node:fs";
import { prepare } from "../api/prepare.mjs";
import { validateSnapshot } from "./tools.mjs";

// Keep the MCP artifact separate so an API rebuild cannot bypass this check.
const output = new URL("./snapshot.json", import.meta.url);
rmSync(output, { force: true });
const snapshot = prepare();
validateSnapshot(snapshot);
writeFileSync(output, JSON.stringify(snapshot) + "\n", { flag: "wx" });
