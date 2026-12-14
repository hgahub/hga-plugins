// Count only the answer lines voluntarily supplied by respondents. Never read a mailbox.
import { createInterface } from "node:readline";

const totals = { responses: 0, completed: 0, rated: 0, useful: 0 };
for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity })) {
  if (!/^HGA1 (first=yes useful=(yes|no)|first=no useful=na)$/.test(line)) {
    console.error(`Invalid response on line ${totals.responses + 1}.`);
    process.exitCode = 1;
    break;
  }
  totals.responses++;
  if (line.includes("first=yes")) totals.completed++;
  if (!line.endsWith("=na")) totals.rated++;
  if (line.endsWith("=yes")) totals.useful++;
}
if (!process.exitCode) {
  const { responses, completed, rated, useful } = totals;
  console.log(JSON.stringify({
    ...totals,
    completionRate: responses ? completed / responses : null,
    usefulnessRate: rated ? useful / rated : null,
  }));
}
