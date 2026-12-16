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

// null sourcePR always means simulated. No report, fragment or publisher upload feeds this list.
export const releases = readCatalogue({
  schema: 1,
  releases: [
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
