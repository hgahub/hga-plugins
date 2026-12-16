// Positional wire contract v1. Changing the meaning or order requires a new version.
export const topics = [
  [
    "Data & marketing",
    [
      [
        "privacy.telemetry_opt_in",
        "Telemetry",
        "No telemetry or opt-in only",
        "Possible default or undocumented telemetry",
      ],
      [
        "hidden_functions.tracking_sdk",
        "Tracking libraries",
        "No matching SDK detected",
        "A tracking library was flagged",
      ],
      [
        "privacy.personal_data_in_logs",
        "Personal data in logs",
        "No matching log use reported",
        "Possible personal data in logs",
      ],
    ],
    "Source checks cannot establish what a running build sends. A library may be present but inactive.",
  ],
  [
    "Hidden behavior",
    [
      [
        "hidden_functions.outbound_endpoints",
        "Network destinations",
        "No unexplained hosts reported",
        "Unexplained destination flagged",
      ],
      [
        "hidden_functions.undocumented_switches",
        "Undocumented switches",
        "No hidden switch reported",
        "Undocumented switch flagged",
      ],
    ],
    "A source review cannot rule out remote changes or behavior in a different build.",
  ],
  [
    "Data exposure",
    [
      [
        "privacy.personal_data_files",
        "Personal data files",
        "No matching files reported",
        "Potential personal data found",
      ],
      [
        "security.sensitive_files_tracked",
        "Sensitive files",
        "No matching files reported",
        "Sensitive files flagged",
      ],
    ],
    "Actual data leaks are unknown. These checks cover files in the repository, not live traffic or server access.",
  ],
  [
    "Stability & reliability",
    [
      ["functionality.tests_pass", "Test run", "Reported passing", "Test run failed"],
      [
        "reliability.error_handling",
        "Error handling",
        "No unhandled error flagged",
        "Error handling gap reported",
      ],
      ["reliability.ci_configured", "Continuous integration", "Configuration found", "Configuration missing"],
    ],
    "Crash frequency, uptime and performance on your device are unknown.",
  ],
  [
    "Leaving the app",
    [
      ["exit.data_export", "Access to your data", "Export or open files reported", "No open export reported"],
      ["exit.vendor_lock_in", "Vendor dependence", "No tight coupling reported", "Vendor coupling flagged"],
    ],
    "Export does not guarantee deletion. Uninstalling an app may leave account data on a server.",
  ],
];
export const questions = [
  [
    "Marketing data",
    "None",
    "Device identifiers",
    "Usage events",
    "Contact details",
    "Multiple categories",
    "Other",
  ],
  [
    "Recipients of marketing data",
    "None",
    "Developer only",
    "Analytics providers",
    "Advertising partners",
    "Multiple parties",
  ],
  [
    "Retention",
    "Device only",
    "Up to 30 days",
    "Up to one year",
    "Until deletion",
    "Indefinite",
    "Varies by category",
  ],
  ["Account deletion", "No account", "In the app", "On the web", "Contact support", "Unavailable"],
  [
    "After uninstall",
    "Local data removed",
    "Files remain",
    "Cloud data remains",
    "Local and cloud data remain",
  ],
];
export const checks = topics.flatMap((t) => t[1]);
// V2 keeps the 12 source positions. Declaration keys and choice indexes are part of the wire format.
// A zero selection always means unknown. Keep these options separate from the pilot.
export const fields = {
  purpose: [
    "Purpose of off-device use",
    "No transfers",
    "App features only",
    "Diagnostics only",
    "Analytics only",
    "Marketing only",
    "Multiple, including marketing",
    "Multiple, excluding marketing",
  ],
  categories: [
    "Data sent off device",
    "None",
    "Device identifiers",
    "Usage events",
    "Contact details",
    "Diagnostics",
    "User content",
    "Multiple categories",
    "Other",
  ],
  recipients: [
    "Data recipients",
    "None",
    "Developer only",
    "Service providers",
    "Advertising partners",
    "Multiple parties",
    "Other",
  ],
  consent: [
    "Consent for transfers",
    "No transfers",
    "Opt-in before sending",
    "Enabled by default",
    "Required to use app",
    "Varies by purpose",
  ],
  marketing: [
    "Marketing data",
    "None",
    "Device identifiers",
    "Usage events",
    "Contact details",
    "Multiple categories",
    "Other",
  ],
  partners: [
    "Marketing recipients",
    "None",
    "Developer only",
    "Analytics providers",
    "Advertising partners",
    "Multiple parties",
    "Other",
  ],
  retention: [
    "Retention",
    "Device only",
    "Up to 30 days",
    "Up to one year",
    "Until deletion",
    "Indefinite",
    "Varies by category",
  ],
  export: ["Data export", "In the app", "On the web", "Open local files", "Contact support", "Unavailable"],
  erasure: [
    "Stored data deletion",
    "In the app",
    "On the web",
    "Delete local files",
    "Contact support",
    "Automatic expiry only",
    "Unavailable",
  ],
  deletion: ["Account deletion", "No account", "In the app", "On the web", "Contact support", "Unavailable"],
  uninstall: [
    "After uninstall",
    "Local data removed",
    "Files remain",
    "Cloud data remains",
    "Local and cloud data remain",
  ],
};
export const platforms = ["Unknown", "Android", "iOS", "Web", "Windows", "macOS", "Linux", "Other"];
export const transfers = [
  "Unknown",
  "No transfer observed in this run",
  "Transfer observed, purpose unknown",
  "Marketing transfer observed",
];
const invalid = () => {
  throw new Error("Invalid disclosure");
};
export function validDate(value) {
  return (
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value &&
    value <= new Date(Date.now() + 86400000).toISOString().slice(0, 10)
  );
}
const index = (value, options) => Number.isInteger(value) && value >= 0 && value < options.length;
const release = (value) => typeof value === "string" && /^[a-zA-Z0-9._+-]{1,24}$/.test(value);
export function exactKeys(value, keys) {
  return (
    value !== null &&
    typeof value === "object" &&
    !Array.isArray(value) &&
    Object.keys(value).length === keys.length &&
    keys.every((key) => Object.hasOwn(value, key))
  );
}

function validateV2(data) {
  const [, , , , , , answers, platform, build, declared, run] = data;
  if (
    data.length !== 11 ||
    !exactKeys(answers, Object.keys(fields)) ||
    Object.entries(fields).some(([key, options]) => !index(answers[key], options)) ||
    !index(platform, platforms) ||
    (build !== null && !release(build)) ||
    (declared !== null && !validDate(declared))
  )
    invalid();
  if (measurementError(run, platform, build)) invalid();
}

// The builder and the public reader enforce the same measurement contract.
export function measurementError(run, platform, build) {
  if (run === null) return "";
  if (
    !platform ||
    !build ||
    !exactKeys(run, ["date", "transfer", "sessions", "crashed", "unresponsive"]) ||
    !validDate(run.date) ||
    !index(run.transfer, transfers)
  )
    return "For runtime observations, provide a platform, public build ID and valid measurement date.";
  const { sessions, crashed, unresponsive } = run;
  const counts = [crashed, unresponsive].filter((n) => n !== null);
  if (!counts.length) {
    if (sessions !== null || !run.transfer)
      return "Report network activity or give a session total and at least one affected count.";
  } else if (
    !Number.isInteger(sessions) ||
    sessions < 1 ||
    sessions > 1000000000 ||
    counts.some((n) => !Number.isInteger(n) || n < 0 || n > sessions)
  )
    return "Give a positive session total and keep each affected count between zero and that total.";
  return "";
}

export function isDisclosureName(name) {
  return typeof name === "string" && /^[\p{L}\p{M}\p{N} ._+()&’-]{1,60}$/u.test(name) && name.trim() !== "";
}

function validate(data) {
  if (!Array.isArray(data)) invalid();
  const [format, name, version, date, hga, results, statements] = data;
  if (
    !isDisclosureName(name) ||
    !release(version) ||
    typeof hga !== "string" ||
    !/^\d{1,4}\.\d{1,4}\.\d{1,4}$/.test(hga) ||
    !validDate(date) ||
    typeof results !== "string" ||
    results.length !== checks.length ||
    !/^[?+-]+$/.test(results)
  )
    invalid();
  if (format === 1) {
    if (
      data.length !== 7 ||
      !Array.isArray(statements) ||
      statements.length !== questions.length ||
      questions.some((options, i) => !index(statements[i], options))
    )
      invalid();
  } else if (format === 2) validateV2(data);
  else invalid();
  return data;
}

// Warnings are derived on read, never accepted from the link. Retain all original statements.
export function conflicts(data) {
  const [format, , , , , results, answers, , , , run] = data;
  if (format === 1) return [];
  const notes = [];
  const { purpose, categories, recipients, consent, marketing, partners } = answers;
  // For the four transfer questions, 1 means none. Purposes 5 and 6 explicitly include marketing.
  const noTransfers = [purpose, categories, recipients, consent].includes(1);
  const usesMarketing = [5, 6].includes(purpose) || marketing > 1 || partners > 1;
  // Purpose 1 already triggers the transfer warning. Keep independent marketing conflicts visible.
  const noMarketing = [2, 3, 4, 7].includes(purpose) || marketing === 1 || partners === 1;
  if (
    noTransfers &&
    ([purpose, categories, recipients, consent].some((v) => v > 1) || usesMarketing || run?.transfer >= 2)
  )
    notes.push("A no-transfer statement conflicts with another answer or a reported transfer.");
  if (noMarketing && (usesMarketing || run?.transfer === 3))
    notes.push("A statement excludes marketing, but another entry reports marketing use.");
  if (answers.retention === 1 && [3, 4].includes(answers.uninstall))
    notes.push(
      "Retention is listed as device only, but the developer also reports that cloud data remains after uninstall.",
    );
  const status = (id) => results[checks.findIndex(([key]) => key === id)];
  if (consent === 2 && status("privacy.telemetry_opt_in") === "-")
    notes.push(
      "The developer reports opt-in, but the source review flagged possible default or undocumented telemetry.",
    );
  if (answers.export === 5 && status("exit.data_export") === "+")
    notes.push("The developer reports no export, but the source review found export or open files.");
  return notes;
}
function sourceResults(report) {
  if (
    report?.schema !== 1 ||
    typeof report.date !== "string" ||
    !/^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2}))?$/.test(report.date) ||
    !Number.isFinite(Date.parse(report.date)) ||
    !Array.isArray(report.checks) ||
    report.checks.length > 500 ||
    !report.checks.length
  )
    invalid();
  const byID = new Map();
  for (const row of report.checks) {
    if (
      typeof row?.check_id !== "string" ||
      byID.has(row.check_id) ||
      !["ok", "failed", "not_assessed", "informational"].includes(row.status)
    )
      invalid();
    const evidence = Array.isArray(row.evidence) ? row.evidence : [];
    const commands = evidence.filter((e) => e?.kind === "command");
    const supported =
      row.check_id === "functionality.tests_pass"
        ? commands.length > 0 &&
          commands.every((e) => Number.isInteger(e.exit_code) && (row.status !== "ok" || e.exit_code === 0))
        : evidence.some((e) => e?.kind === "file" || e?.kind === "command");
    byID.set(row.check_id, supported && row.applicable !== false ? row.status : "not_assessed");
  }
  if (!checks.some(([id]) => byID.has(id))) invalid();
  const values = checks
    .map(([id]) => {
      const s = byID.get(id);
      return s === "ok" ? "+" : s === "failed" ? "-" : "?";
    })
    .join("");
  return [report.date.slice(0, 10), report.skill_version, values];
}
export function project(report, name, version, statements = questions.map(() => 0)) {
  return validate([1, name, version, ...sourceResults(report), statements]);
}

export function projectV2(
  report,
  { name, version, answers = {}, platform = 0, build = null, declared = null, run = null },
) {
  const statements = Object.fromEntries(
    Object.keys(fields).map((key) => [key, Object.hasOwn(answers, key) ? answers[key] : 0]),
  );
  const measurement =
    run === null
      ? null
      : {
          date: run.date,
          transfer: run.transfer,
          sessions: run.sessions,
          crashed: run.crashed,
          unresponsive: run.unresponsive,
        };
  return validate([
    2,
    name,
    version,
    ...sourceResults(report),
    statements,
    platform,
    build,
    declared,
    measurement,
  ]);
}
export function encode(data) {
  const hash = "#r/" + encodeURIComponent(JSON.stringify(validate(data)));
  if (hash.length > 2400) invalid();
  return hash;
}
export function decode(hash) {
  if (!hash.startsWith("#r/") || hash.length > 2400) invalid();
  return validate(JSON.parse(decodeURIComponent(hash.slice(3))));
}
