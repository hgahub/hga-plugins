// Reviewed, public-only data. Keep this contract independent of share-link versions.
import { exactKeys, fields, isDisclosureName, measurementError, platforms, transfers, validDate } from "./disclosure.mjs";

const observations = {
  trackers: ["Tracking libraries", "Library found", "No match in source"],
  export: ["Export controls", "Export option found", "No option found"],
  logs: ["Personal data in logs", "Possible exposure", "No match in source"],
};
const claims = { marketing: fields.marketing, retention: fields.retention, deletion: fields.deletion, uninstall: fields.uninstall };

function choices(values, labels) {
  return exactKeys(values, Object.keys(labels)) && Object.entries(labels).every(([key, options]) =>
    Number.isInteger(values[key]) && values[key] >= 0 && values[key] < options.length);
}

const slug = (s) => typeof s === "string" && /^[a-z0-9][a-z0-9-]{0,47}$/.test(s);
const token = (s) => typeof s === "string" && /^[A-Za-z0-9][A-Za-z0-9.+_-]{0,23}$/.test(s);
const keys = ["id", "app", "name", "platform", "version", "build", "reviewed", "sourcePR",
  "editorial", "publisher", "run", "correctionPR"];
const reference = (n) => n === null || (Number.isSafeInteger(n) && n > 0);

export function readCatalogue(data) {
  const invalid = () => { throw new Error("Invalid public catalogue"); };
  if (!exactKeys(data, ["schema", "releases"]) || data.schema !== 1 || !Array.isArray(data.releases)) invalid();
  const ids = new Set(), builds = new Set(), names = new Map();
  for (const r of data.releases) {
    if (!exactKeys(r, keys) || !slug(r.id) || !slug(r.app) || !isDisclosureName(r.name) ||
        r.name !== r.name.trim() || platforms.indexOf(r.platform) <= 0 ||
        !token(r.version) || !token(r.build) || !validDate(r.reviewed) ||
        !reference(r.sourcePR) || !reference(r.correctionPR) ||
        !choices(r.editorial, observations) || !choices(r.publisher, claims) ||
        measurementError(r.run, r.platform, r.build) || (r.run && r.run.date > r.reviewed)) invalid();
    const key = [r.app, r.platform, r.version, r.build].join("/");
    if (ids.has(r.id) || builds.has(key) || (names.has(r.app) && names.get(r.app) !== r.name)) invalid();
    names.set(r.app, r.name);
    ids.add(r.id);
    builds.add(key);
  }
  return [...data.releases].sort((a, b) => b.reviewed.localeCompare(a.reviewed) || a.id.localeCompare(b.id));
}

// One synthetic test matrix per build. Repeat runs confirm the counts, never inflate them.
export const maskingResults = {
  "1.0.2": {
    sha256: "62182cb7175051da05d7a9394001735092513b2d29a5dac3515d83c43467bd6f",
    counts: {
      lf: { refused: 3 }, lfPartial: { refused: 3 },
      crlf: { refused: 3 }, crlfPartial: { refused: 3 }, inline: { masked: 2 },
    },
  },
  "1.0.1": {
    sha256: "82b043e5e04c27e0a29245441fec0b0a0f4b561748cbf716dbb556dad48562c8",
    counts: {
      lf: { refused: 1, returned: 2 }, lfPartial: { refused: 1, returned: 2 },
      crlf: { refused: 1, returned: 2 }, crlfPartial: { refused: 1, returned: 2 }, inline: { masked: 2 },
    },
  },
};

const commits = {
  "1.0.2": "4e97728decb3452aac7550f67bba796cb8cf40ae",
  "1.0.1": "f7a44ee594c595f1e494c4b035f7448b1e90c251",
};
const desktop = Object.entries(commits).map(([version, commit]) => ({
  id: "desktop-" + version.replaceAll(".", "-"), app: "hga-app-review", name: "HGA App Review",
  platform: "macOS", version, build: commit.slice(0, 7), reviewed: "2026-12-16", sourcePR: 196, correctionPR: null,
  editorial: { trackers: 0, export: 0, logs: 0 },
  publisher: { marketing: 0, retention: 0, deletion: 0, uninstall: 0 },
  run: null,
}));
// Only the two curated records carry these results. No lookup by user-supplied version.
export const isMaskingStudy = (r) => desktop.includes(r);
export const studyCommit = (r) => isMaskingStudy(r) ? commits[r.version] : null;

// null sourcePR always means simulated. No report, fragment or publisher upload feeds this list.
export const releases = readCatalogue({
  schema: 1,
  releases: [
    ...desktop,
    {
      id: "trails-21", app: "pocket-trails", name: "Pocket Trails", platform: "Android",
      version: "2.1", build: "210", reviewed: "2026-12-15", sourcePR: null, correctionPR: null,
      editorial: { trackers: 2, export: 1, logs: 0 },
      publisher: { marketing: 1, retention: 2, deletion: 2, uninstall: 3 },
      run: { date: "2026-12-14", transfer: 2, sessions: 50, crashed: 0, unresponsive: null },
    },
    {
      id: "notes-14", app: "quiet-notes", name: "Quiet Notes", platform: "iOS",
      version: "1.4", build: "144", reviewed: "2026-12-14", sourcePR: null, correctionPR: null,
      editorial: { trackers: 0, export: 1, logs: 2 },
      publisher: { marketing: 0, retention: 1, deletion: 1, uninstall: 1 },
      run: { date: "2026-12-12", transfer: 1, sessions: 20, crashed: 1, unresponsive: 0 },
    },
    {
      id: "trails-20", app: "pocket-trails", name: "Pocket Trails", platform: "Android",
      version: "2.0", build: "200", reviewed: "2026-12-11", sourcePR: null, correctionPR: null,
      editorial: { trackers: 1, export: 2, logs: 0 },
      publisher: { marketing: 3, retention: 2, deletion: 4, uninstall: 3 },
      run: { date: "2026-12-10", transfer: 3, sessions: 25, crashed: 2, unresponsive: 1 },
    },
    {
      id: "notes-13", app: "quiet-notes", name: "Quiet Notes", platform: "iOS",
      version: "1.3", build: "132", reviewed: "2026-12-09", sourcePR: null, correctionPR: null,
      editorial: { trackers: 0, export: 2, logs: 1 },
      publisher: { marketing: 0, retention: 1, deletion: 1, uninstall: 0 },
      run: null,
    },
  ],
});

export function filterReleases(records, { app = "", platform, version, date }) {
  const term = app.trim().toLowerCase();
  return records.filter((r) =>
    (r.name.toLowerCase().includes(term) || r.app.includes(term)) &&
    (!platform || r.platform === platform) && (!version || r.version === version) &&
    (!date || r.reviewed === date));
}

export function compatible(a, b) {
  return a.id !== b.id && a.app === b.app && a.platform === b.platform &&
    isMaskingStudy(a) === isMaskingStudy(b) &&
    (a.sourcePR === null) === (b.sourcePR === null);
}

export function selection(hash, records = releases) {
  const parts = hash.split("/");
  if (parts[0] !== "#release" || (parts.length !== 2 && parts.length !== 3)) return null;
  const rows = parts.slice(1).map((id) => records.find((r) => r.id === id));
  return rows.every(Boolean) && (rows.length === 1 || compatible(...rows)) ? rows : null;
}

function answers(source, labels) {
  return Object.entries(labels).map(([key, choices]) => [
    choices[0], (r) => r[source][key] ? choices[r[source][key]] : "Unknown",
  ]);
}
const count = (key) => (r) => r.run?.[key] == null ? "Unknown" : r.run[key] + " of " + r.run.sessions;

const multiline = [
  ["LF · Whole file", "lf"], ["LF · Value line only", "lfPartial"],
  ["CRLF · Whole file", "crlf"], ["CRLF · Value line only", "crlfPartial"],
];
function outcomes(record, keys) {
  const counts = keys.map((key) => maskingResults[record.version].counts[key]);
  const sum = (field) => counts.reduce((total, c) => total + (c[field] ?? 0), 0);
  return { returned: sum("returned"), refused: sum("refused") };
}
export function maskingSummary(record) {
  const { returned, refused } = outcomes(record, multiline.map(([, key]) => key));
  return returned + " of " + (returned + refused) + " reads returned the marker.";
}
export const maskingSections = [
  ["Multiline inputs", "Each row covers three input formats. LF and CRLF are two ways to mark a line break.",
    multiline.map(([label, key]) => [label, (r) => {
      const { returned, refused } = outcomes(r, [key]);
      return returned + " returned\n" + refused + " refused";
    }])],
  ["Single-line control", "The reader must mask the middle line and preserve both neighboring lines.",
    [["Both line endings", (r) => maskingResults[r.version].counts.inline.masked + " of 2 masked"]]],
];

export const sections = [
  ["Editorial observations", "Source inspection can miss dynamically loaded code. A match does not establish runtime behavior.",
    answers("editorial", observations)],
  ["Publisher claims", "These answers come from the publisher. They have not been independently confirmed.",
    answers("publisher", claims)],
  ["Runtime measurements", "One sample per build. Sample sizes can differ. Zero applies only to the sessions counted.",
    [
      ["Test date", (r) => r.run?.date ?? "Unknown"],
      ["Network activity", (r) => transfers[r.run?.transfer ?? 0]],
      ["Sessions with a crash", count("crashed")],
      ["Sessions with a freeze", count("unresponsive")],
    ]],
];
