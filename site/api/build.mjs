import { writeFileSync, rmSync } from "node:fs";
import { prepare } from "./prepare.mjs";

const output = new URL("./snapshot.json", import.meta.url);
rmSync(output, { force: true });
writeFileSync(output, JSON.stringify(prepare()) + "\n", { flag: "wx" });
