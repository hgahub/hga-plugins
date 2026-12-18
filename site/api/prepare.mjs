// Build from trusted repository code only. Never read a report, registry or dashboard.
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { isMaskingStudy, maskingResults, releases, studyCommit } from "../public/catalogue.mjs";

const repo = "https://github.com/hgahub/hga-plugins/";
const method = repo + "blob/07ba5294f27be0ca5d5bff0d2e1d380057144e6d/site/masking.md";

// A catalogue entry or PR number alone never grants API publication rights.
// Pin the complete public projection including its review window and withdrawal.
const approvals = new Map([
  ["desktop-1-0-1", { expires_on: "2027-06-16", withdrawn_on: null,
    digest: "1adc2808c4f8c992e9f5343129f215eb6469f3393874dd7c8a89ff9ee62f714c" }],
  ["desktop-1-0-2", { expires_on: "2027-06-16", withdrawn_on: null,
    digest: "f952428d33cf8eed49500f333c81da9c77d75223968696d3e0618253e43d1c37" }],
]);

// Format a catalogue study. Only prepareReviews checks publication rights.
export function projectStudy(r, { expires_on, withdrawn_on }) {
  if (!isMaskingStudy(r) || !r.sourcePR) throw Error("Unexpected evidence source");
  const { id, app, name, platform, version, build, reviewed, sourcePR, correctionPR } = r;
  const { sha256, counts } = maskingResults[version];
  const split = [counts.lf, counts.lfPartial, counts.crlf, counts.crlfPartial];
  const sum = (field) => split.reduce((n, row) => n + (row[field] ?? 0), 0);
  return {
    id, app, name, platform, version, build, reviewed,
    expires_on, withdrawn_on,
    source: {
      review: repo + "pull/" + sourcePR, evidence: method,
      correction: correctionPR ? repo + "pull/" + correctionPR : null,
      commit: repo + "commit/" + studyCommit(r), sha256,
    },
    evidence: {
      kind: "publisher-masking-test", method: "HGA maintainers read synthetic markers with the packaged Desktop reader.",
      multiline: { returned: sum("returned"), refused: sum("refused") },
      single_line: { masked: counts.inline.masked, total: 2 },
      counts,
    },
    counterexample: "Both builds masked both single-line controls. Refusing every read would fail this control.",
    limit: "Paired reads are correlated. Local output cannot establish network transmission or complete secret detection.",
  };
}

function validDay(value) {
  return typeof value === "string" && Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value;
}

export function prepareReviews(rows) {
  return rows.filter((r) => approvals.has(r.id)).map((r) => {
    const approval = approvals.get(r.id);
    if (!validDay(approval.expires_on) || approval.expires_on <= r.reviewed ||
        (approval.withdrawn_on !== null && !validDay(approval.withdrawn_on)))
      throw Error("Invalid review window");
    const review = projectStudy(r, approval);
    const digest = createHash("sha256").update(JSON.stringify(review)).digest("hex");
    if (digest !== approval.digest) throw Error("Unapproved review revision");
    return review;
  });
}

// Probe separately so a rejected evidence file never triggers an interpreter retry.
export function pythonCommand(platform = process.platform, probe = spawnSync) {
  const candidates = platform === "win32"
    ? [["python"], ["py", "-3"], ["python3"]]
    : [["python3"], ["python"]];
  for (const [command, ...args] of candidates) {
    const result = probe(command, [...args, "-I", "-c", "import sys; print(sys.version_info >= (3, 9))"],
      { encoding: "utf8", timeout: 5000 });
    if (result.status === 0 && result.stdout.trim() === "True") return [command, ...args];
  }
  throw Error("Python 3.9 or later required");
}

export function prepare() {
  // The offline loader checks the entire library against its trusted pins first.
  const loader = fileURLToPath(new URL("../../scripts/recognize.py", import.meta.url));
  const [command, ...args] = pythonCommand();
  const result = JSON.parse(execFileSync(command, [...args, "-I", loader], { encoding: "utf8" }));
  if (result.schema !== 1 || !Array.isArray(result.patterns)) throw Error("Unknown library");
  return { schema: 1, patterns: result.patterns, reviews: prepareReviews(releases) };
}
