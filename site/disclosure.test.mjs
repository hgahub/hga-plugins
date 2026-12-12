import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  project,
  projectV2,
  encode,
  decode,
  checks,
  questions,
  fields,
  conflicts,
} from "./public/disclosure.mjs";
const report = {
  schema: 1,
  skill_version: "1.5.0",
  date: "2026-12-10",
  repository: "private/repo",
  commit: "a1ce7da",
  checks: [
    {
      check_id: "functionality.tests_pass",
      status: "ok",
      evidence: [{ kind: "command", exit_code: 0, output: "private output" }],
    },
    {
      check_id: "reliability.error_handling",
      status: "failed",
      summary: "private findings",
      evidence: [{ kind: "file", path: "private/path" }],
    },
    { check_id: "future.check", status: "ok", fix: "private instructions" },
  ],
};
test("real HGA example uses supported check IDs", () => {
  const base = new URL("../plugins/hga/skills/app-review/assets/", import.meta.url);
  const read = (path) => JSON.parse(readFileSync(new URL(path, base), "utf8"));
  const ids = read("checks.json").checks.map((c) => c.check_id);
  assert.ok(checks.every(([id]) => ids.includes(id)));
  const data = project(read("example-report.json"), "Example", "1.0");
  assert.deepEqual(decode(encode(data)), data);
});
test("only allowlisted data leaves the file, with unknowns preserved", () => {
  const data = project(report, "Árvíz", "2.0", [1, 2, 3, 4, 0]);
  assert.deepEqual(data, [1, "Árvíz", "2.0", "2026-12-10", "1.5.0", "???????+-???", [1, 2, 3, 4, 0]]);
  assert.deepEqual(decode(encode(data)), data);
  assert.doesNotMatch(encode(data), /private|a1ce7da/);
  assert.equal(questions.length, 5);
});
test("reject unsupported, duplicate, malformed and empty inputs", () => {
  for (const changes of [
    { schema: 2 },
    { date: "2026-02-31" },
    { checks: [] },
    { checks: [null] },
    { checks: report.checks.concat(report.checks) },
    { checks: [{ check_id: "exit.data_export", status: "maybe" }] },
  ])
    assert.throws(() => project({ ...report, ...changes }, "Demo", "1"));
});
test("malformed public links fail closed", () => {
  const d = project(report, "Demo", "1");
  for (const hash of ["#r/%", "#r/[]", "#r/" + "a".repeat(2401), "#other"]) assert.throws(() => decode(hash));
  for (const [k, v] of [
    [0, 2],
    [1, "<script>"],
    [2, "private/path"],
    [3, "invalid"],
    [4, []],
    [5, "+"],
    [6, [9, 0, 0, 0, 0]],
    [7, "extra"],
  ]) {
    const data = d.slice();
    data[k] = v;
    assert.throws(() => decode("#r/" + encodeURIComponent(JSON.stringify(data))));
  }
});
test("a file reference alone cannot substantiate a successful test run", () => {
  const row = { ...report.checks[0], evidence: [{ kind: "file", path: "missing", line: 99999 }] };
  const data = project({ ...report, checks: [row] }, "Demo", "1");
  assert.equal(data[5], "?".repeat(checks.length));
  row.evidence = [{ kind: "command", exit_code: 1 }];
  assert.equal(project({ ...report, checks: [row] }, "Demo", "1")[5], data[5]);
});

const base = { name: "Example", version: "2.0" };
const sample = {
  ...base,
  platform: 1,
  build: "208",
  declared: "2026-12-09",
  answers: {
    purpose: 6,
    categories: 7,
    recipients: 4,
    consent: 2,
    marketing: 2,
    partners: 4,
    retention: 2,
    export: 1,
    erasure: 4,
    deletion: 2,
    uninstall: 3,
  },
  run: { date: "2026-12-11", transfer: 3, sessions: 50, crashed: 0, unresponsive: 3 },
};
const hashOf = (data) => "#r/" + encodeURIComponent(JSON.stringify(data));

test("an original pilot link retains its five answers and twelve check positions", () => {
  const pilot =
    "#r/%5B1%2C%22Tiny%20App%22%2C%22demo%22%2C%222026-12-12%22%2C%221.5.0%22%2C%22%2B%3F%2B%2B%2B%2B%2B%2B--%2B%2B%22%2C%5B0%2C0%2C1%2C1%2C2%5D%5D";
  const data = decode(pilot);
  assert.equal(encode(data), pilot);
  assert.deepEqual(
    questions.map((choices, i) => (data[6][i] ? choices[data[6][i]] : "Unknown")),
    ["Unknown", "Unknown", "Device only", "No account", "Files remain"],
  );
  assert.deepEqual(
    checks.map(([id]) => id),
    [
      "privacy.telemetry_opt_in",
      "hidden_functions.tracking_sdk",
      "privacy.personal_data_in_logs",
      "hidden_functions.outbound_endpoints",
      "hidden_functions.undocumented_switches",
      "privacy.personal_data_files",
      "security.sensitive_files_tracked",
      "functionality.tests_pass",
      "reliability.error_handling",
      "reliability.ci_configured",
      "exit.data_export",
      "exit.vendor_lock_in",
    ],
  );
  assert.deepEqual(conflicts(data), []);
});

test("v2 separates dated statements, source checks and measurements and allowlists each layer", () => {
  const extra = { repository: "private/repo", command: "private command", excerpt: "private code" };
  const data = projectV2(
    { ...report, date: "2026-12-10T18:35:10.162+01:00", run: extra },
    {
      ...sample,
      ...extra,
      answers: { ...sample.answers, ...extra },
      run: { ...sample.run, ...extra },
    },
  );
  assert.deepEqual(decode(encode(data)), [
    2,
    "Example",
    "2.0",
    "2026-12-10",
    "1.5.0",
    "???????+-???",
    sample.answers,
    1,
    "208",
    "2026-12-09",
    sample.run,
  ]);
  assert.doesNotMatch(encode(data), /private|a1ce7da|command|excerpt|repository/);
  assert.deepEqual(conflicts(data), []);
});

test("even all positive source checks leave declarations and runtime unknown", () => {
  const rows = checks.map(([check_id]) => ({ ...report.checks[0], check_id }));
  const data = decode(
    encode(projectV2({ ...report, checks: rows, run: sample.run, answers: sample.answers }, base)),
  );
  assert.equal(data[5], "+".repeat(12));
  assert.deepEqual(Object.keys(data[6]), Object.keys(fields));
  assert.ok(Object.values(data[6]).every((v) => v === 0));
  assert.deepEqual(data.slice(7), [0, null, null, null]);
});

test("a missing count differs from zero and a network-only observation needs no denominator", () => {
  for (const run of [
    { ...sample.run, transfer: 0, crashed: null, unresponsive: 0 },
    { ...sample.run, transfer: 1, sessions: null, crashed: null, unresponsive: null },
  ]) {
    const data = decode(encode(projectV2(report, { ...sample, run })));
    assert.deepEqual(data[10], run);
    assert.deepEqual(conflicts(data), []);
  }
});

test("a single transfer conflict is reported once, independent marketing conflicts stay visible", () => {
  const warnings = (answers) => conflicts(projectV2(report, { ...base, answers }));
  assert.equal(warnings({ purpose: 1, marketing: 2 }).length, 1);
  assert.match(warnings({ purpose: 1, marketing: 2 })[0], /no-transfer/);
  assert.equal(warnings({ purpose: 1, partners: 4 }).length, 1);
  assert.equal(warnings({ purpose: 1, marketing: 1, partners: 4 }).length, 2);
  assert.deepEqual(warnings({ purpose: 2, retention: 1 }), []);
});

test("conflicting signals remain visible without silently picking a winner", () => {
  const answers = { purpose: 1, marketing: 1, partners: 4, consent: 2, export: 5 };
  const rows = [
    { ...report.checks[1], check_id: "privacy.telemetry_opt_in" },
    { ...report.checks[0], check_id: "exit.data_export" },
  ];
  const data = decode(encode(projectV2({ ...report, checks: rows }, { ...sample, answers })));
  const warnings = conflicts(data);
  assert.equal(warnings.length, 4);
  for (const term of ["no-transfer", "marketing", "opt-in", "export"])
    assert.ok(warnings.some((w) => w.includes(term)));
  assert.equal(data[5], "-?????????+?");
  assert.equal(data[6].marketing, 1);
  assert.equal(data[10].transfer, 3);
  assert.equal(conflicts(projectV2(report, { ...base, answers: { purpose: 2, marketing: 2 } })).length, 1);
});

test("ambiguous command evidence and excluded checks cannot become passing results", () => {
  const evidence = [...report.checks[0].evidence, { kind: "command", exit_code: 1 }];
  const rows = [
    { ...report.checks[0], evidence },
    { ...report.checks[1], status: "ok", applicable: false },
  ];
  assert.equal(projectV2({ ...report, checks: rows }, base)[5], "?".repeat(12));
});

test("both reader and writer reject unknown fields, malformed measurements and missing scope", () => {
  const valid = projectV2(report, sample);
  const run = sample.run;
  for (const [i, v] of [
    [0, 3],
    [0, 1],
    [6, {}],
    [6, { ...sample.answers, secret: "private" }],
    [6, { ...sample.answers, consent: 9 }],
    [6, { ...sample.answers, purpose: "1" }],
    [6, { ...sample.answers, export: -1 }],
    [7, 0],
    [7, 10],
    [8, null],
    [8, "private/path"],
    [9, "2026-02-31"],
    [10, { ...run, path: "private" }],
    [10, { ...run, transfer: 9 }],
    [10, { ...run, date: "9999-12-31" }],
    [10, { ...run, crashed: 51 }],
    [10, { ...run, crashed: -1 }],
    [10, { ...run, unresponsive: 1.5 }],
    [10, { ...run, sessions: 0 }],
    [10, { ...run, sessions: null }],
    [10, { ...run, crashed: null, unresponsive: null }],
    [10, { ...run, transfer: 0, sessions: null, crashed: null, unresponsive: null }],
    [11, "extra"],
  ]) {
    const data = valid.slice();
    data[i] = v;
    assert.throws(() => encode(data));
    assert.throws(() => decode(hashOf(data)));
  }
  assert.throws(() => projectV2({ ...report, date: "2026-12-10 private" }, base));
  assert.throws(() => projectV2(report, { ...base, run }));
});

test("deletion, account closure and uninstall can differ, including on an app without accounts", () => {
  const data = decode(
    encode(projectV2(report, { ...base, answers: { retention: 1, erasure: 4, deletion: 1, uninstall: 3 } })),
  );
  const answers = data[6];
  assert.equal(fields.erasure[answers.erasure], "Contact support");
  assert.equal(fields.deletion[answers.deletion], "No account");
  assert.equal(fields.uninstall[answers.uninstall], "Cloud data remains");
  assert.match(conflicts(data)[0], /cloud data/);
});

test("the largest allowed public inputs fit in a decodable fragment", () => {
  const data = projectV2(report, {
    ...sample,
    name: "𐐀".repeat(60),
    version: "1".repeat(24),
    build: "b".repeat(24),
    run: { ...sample.run, sessions: 1000000000, crashed: 1000000000, unresponsive: 1000000000 },
  });
  assert.deepEqual(decode(encode(data)), data);
});
