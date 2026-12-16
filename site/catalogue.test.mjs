import test from "node:test";
import assert from "node:assert/strict";
import {
  readCatalogue, releases, compatible, filterReleases, selection, sections,
  isMaskingStudy, maskingSections, maskingSummary, maskingResults, studyCommit,
} from "./public/catalogue.mjs";

const data = (...rows) => ({ schema: 1, releases: rows });
const sample = releases.find((r) => r.id === "trails-21");

test("combine app name or ID, platform, exact version and review day", () => {
  const match = { app: " POCKET-TR ", platform: "Android", version: "2.1", date: "2026-12-15" };
  assert.deepEqual(filterReleases(releases, match), [sample]);
  assert.deepEqual(filterReleases(releases, { ...match, app: "T TRAI" }), [sample]);
  for (const change of [{ app: "absent" }, { platform: "iOS" }, { version: "2" }, { date: "2026-12-14" }])
    assert.deepEqual(filterReleases(releases, { ...match, ...change }), []);
  assert.deepEqual(filterReleases(readCatalogue(data()), {}), []);
  assert.deepEqual(readCatalogue(data(...[...releases].reverse())), releases);
});

test("reject unknown fields, badges and private evidence at every level without echoing input", () => {
  const bad = [
    null, { ...data(sample), schema: 2 }, { ...data(sample), notes: "private" },
    ...[{ badge: "verified" }, { independentReview: true }, { repository: "private" },
      { editorial: { ...sample.editorial, evidence: ["private"] } },
      { publisher: { ...sample.publisher, account: "private" } },
      { run: { ...sample.run, command: "private" } },
    ].map((extra) => data({ ...sample, ...extra })),
  ];
  for (const input of bad)
    assert.throws(() => readCatalogue(input), { message: "Invalid public catalogue" });
});

test("reject invalid identifiers, references, calendar dates, codes, measurements and ambiguous builds", () => {
  for (const field of [
    { id: "../x" }, { app: "A/B" }, { name: "test@example.com" }, { platform: "Unknown" },
    { version: "2?path" }, { build: "C:/file" }, { reviewed: "2026-02-29" },
    { sourcePR: "https://example.com" }, { correctionPR: -1 }, { publisher: {} },
    { editorial: { ...sample.editorial, logs: "verified" } },
    { publisher: { ...sample.publisher, marketing: 999 } },
    { run: { ...sample.run, crashed: 51 } }, { run: { ...sample.run, date: "2026-12-16" } },
  ]) assert.throws(() => readCatalogue(data({ ...sample, ...field })), /Invalid public catalogue/);
  for (const field of [{ version: "other" }, { id: "other" }, { id: "other", name: "Other", build: "v3" }])
    assert.throws(() => readCatalogue(data(sample, { ...sample, ...field })));
});

test("release links fail closed for absent, duplicate, cross-app, cross-platform or mixed demo pairs", () => {
  assert.deepEqual(selection("#release/trails-21"), [sample]);
  assert.equal(selection("#release/trails-21/trails-20").length, 2);
  for (const hash of ["#release/", "#release/missing", "#release/trails-21/", "#release/trails-21/trails-21",
    "#release/trails-21/notes-14", "#release/trails-21/missing", "#release/trails-21/trails-20/extra", "#r/%"])
    assert.equal(selection(hash), null);
  const peer = selection("#release/trails-20")[0];
  for (const other of [{ ...peer, platform: "Linux" }, { ...peer, app: "different" }, { ...peer, sourcePR: 17 }]) {
    assert.equal(compatible(sample, other), false);
    assert.equal(selection("#release/trails-21/trails-20", [sample, other]), null);
  }
  assert.equal(readCatalogue(data({ ...sample, sourcePR: 123, correctionPR: 456 }))[0].correctionPR, 456);
});

test("preserve unknowns, measured zero and each build's denominator", () => {
  const measurement = sections.find(([label]) => label === "Runtime measurements")[2];
  const crash = measurement.find(([name]) => name === "Sessions with a crash")[1];
  assert.equal(crash(sample), "0 of 50");
  assert.equal(crash({ ...sample, run: null }), "Unknown");
  assert.equal(crash(selection("#release/trails-20")[0]), "2 of 25");
  assert.equal(measurement.at(-1)[1](sample), "Unknown");
});

test("the Desktop self-test binds each result to its own release in either order", () => {
  const [before, after] = selection("#release/desktop-1-0-1/desktop-1-0-2");
  assert.deepEqual(selection("#release/desktop-1-0-2/desktop-1-0-1"), [after, before]);
  assert.equal(selection("#release/desktop-1-0-2/trails-20"), null);
  assert.equal(compatible(before, { ...after, id: "untested" }), false);
  assert.equal(isMaskingStudy(sample), false);
  assert.equal(studyCommit(sample), null);
  for (const r of [before, after]) {
    assert.ok(isMaskingStudy(r));
    assert.equal(r.sourcePR, 196);
    assert.equal(r.run, null);
    assert.match(studyCommit(r), /^[0-9a-f]{40}$/);
    assert.equal(r.build, studyCommit(r).slice(0, 7));
    assert.match(maskingResults[r.version].sha256, /^[0-9a-f]{64}$/);
  }
  assert.equal(maskingSummary(before), "8 of 12 reads returned the marker.");
  assert.equal(maskingSummary(after), "0 of 12 reads returned the marker.");
  assert.equal(maskingSections[0][2].length, 4);
  for (const [, value] of maskingSections[0][2]) {
    assert.equal(value(before), "2 returned\n1 refused");
    assert.equal(value(after), "0 returned\n3 refused");
  }
});
