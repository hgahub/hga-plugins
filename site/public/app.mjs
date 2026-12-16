import {
  releases, compatible, filterReleases, selection, sections,
  isMaskingStudy, maskingResults, maskingSections, maskingSummary, studyCommit,
} from "./catalogue.mjs";
import {
  topics,
  questions,
  checks,
  fields,
  platforms,
  transfers,
  conflicts,
  measurementError,
  projectV2,
  encode,
  decode,
} from "./disclosure.mjs";

const $ = (id) => document.getElementById(id);
function add(parent, tag, text, cls = "") {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  parent.append(node);
  return node;
}
function options(select, choices) {
  for (const choice of choices) add(select, "option", choice);
  return select;
}
const selects = Object.entries(fields).map(([key, [question, ...choices]]) => {
  const select = add(add($("questions"), "label", question), "select", "");
  select.id = "answer-" + key;
  return [key, options(select, ["Unknown", ...choices])];
});
options($("platform"), platforms);
options($("transfer"), transfers);

function measurement() {
  const date = $("measured").value;
  const transfer = $("transfer").selectedIndex;
  const count = (id) => ($(id).value === "" ? null : $(id).valueAsNumber);
  const sessions = count("sessions");
  const crashed = count("crashed");
  const unresponsive = count("unresponsive");
  if (!date && !transfer && sessions === null && crashed === null && unresponsive === null) return null;
  return { date, transfer, sessions, crashed, unresponsive };
}

function showRuntime(run) {
  const box = $("runtime");
  box.replaceChildren();
  add(box, "h2", "Runtime observations");
  if (!run) {
    add(box, "p", "Unknown. No runtime measurements were supplied for this release.");
    return;
  }
  add(
    box,
    "p",
    "Reported by the developer for the build above on " + run.date + ". HGA did not repeat this run.",
  );
  add(add(box, "div", "Network activity", "row"), "em", transfers[run.transfer]);
  for (const [label, value] of [
    ["Sessions with a crash", run.crashed],
    ["Sessions with a freeze", run.unresponsive],
  ]) {
    add(add(box, "div", label, "row"), "em", value === null ? "Unknown" : value + " of " + run.sessions);
  }
  add(
    box,
    "p",
    "A session can include both events. These observations cover one sample and cannot rule out leaks or predict uptime.",
  );
}
let draft;
function display(data, kind) {
  const [format, name, version, date, hga, results, statements, platform, build, declared, run] = data;
  $("kind").textContent = kind + " · Disclosure v" + format;
  $("appName").textContent = name;
  $("meta").textContent =
    "Version " +
    version +
    (format === 2
      ? " · Platform " + platforms[platform] + " · Build " + (build ?? "unknown")
      : " · Pilot link");
  const warnings = conflicts(data);
  $("conflicts").hidden = !warnings.length;
  const messages = $("conflict-messages");
  messages.replaceChildren();
  for (const text of warnings) add(messages, "p", text);
  $("statements").replaceChildren();
  add($("statements"), "p", declared ? "Declared on " + declared : "Statement date unknown");
  const entries = format === 1 ? questions.entries() : Object.entries(fields);
  for (const [key, choices] of entries) {
    add(
      add($("statements"), "div", choices[0], "row"),
      "em",
      statements[key] ? choices[statements[key]] : "Unknown",
    );
  }
  showRuntime(run);
  $("scope").textContent =
    "Source review · " +
    date +
    " · HGA " +
    hga +
    " · " +
    results.replaceAll("?", "").length +
    " of " +
    checks.length +
    " selected checks have results. The reviewed checkout may differ from the installed build.";
  $("topics").replaceChildren();
  let i = 0;
  for (const [label, rows, limit] of topics) {
    const details = add($("topics"), "details", "");
    details.open = true;
    add(details, "summary", label);
    for (const [id, title, pass, fail] of rows) {
      const row = add(details, "div", "", "row");
      add(add(row, "span", title), "small", id);
      const value = results[i++];
      if (value === "+") add(row, "em", pass, "pass");
      else if (value === "-") add(row, "em", fail, "fail");
      else add(row, "em", "Unknown");
    }
    add(details, "p", limit);
  }
  $("approval").hidden = kind !== "Private preview";
  $("agree").checked = false;
  $("copy").disabled = true;
  $("feedback").textContent = $("url").value = "";
  $("url").hidden = true;
}
// Construct a draft only after consent. Never include report data or the current URL.
function updateReply() {
  const first = $("first").value;
  const completed = first === "yes";
  $("rating").hidden = !completed;
  if (!completed) $("useful").value = "";
  const useful = completed ? $("useful").value : "na";
  const reply = first && useful ? `HGA1 first=${first} useful=${useful}` : "";
  $("reply").textContent = reply || "Choose your answers above.";
  $("opt-in").disabled = !reply;
  const mail = $("email-draft");
  mail.hidden = !reply || !$("opt-in").checked;
  if (mail.hidden) mail.removeAttribute("href");
  else mail.href = "mailto:hga.posta@gmail.com?subject=HGA%20App%20Review&body=" + encodeURIComponent(reply);
}
$("survey").onchange = (event) => {
  if (event.target !== $("opt-in")) $("opt-in").checked = false;
  updateReply();
};
$("survey").onsubmit = (event) => event.preventDefault();

const zip = $("zip-file");
const result = $("zip-result");
zip.onchange = async () => {
  const file = zip.files[0];
  result.textContent = "";
  if (!file) return;
  if (file.size > 5_000_000) {
    result.textContent = "File too large. Choose the standalone Desktop ZIP.";
    return;
  }
  result.textContent = "Checking SHA-256…";
  let message;
  try {
    const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
    const hash = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    message = hash === $("zip-sha").textContent
      ? "Matches the reviewed Desktop 1.0.3 ZIP."
      : "Checksum mismatch. Do not install this file as Desktop 1.0.3.";
  } catch {
    message = "Could not verify the file. Check its SHA-256 manually before installing.";
  }
  if (file === zip.files[0] && location.hash === "#install") result.textContent = message;
};

const filters = $("filters");
for (const key of ["platform", "version"]) {
  const choices = [...new Set(releases.map((r) => r[key]))].sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
  options($("search-" + key), choices);
}
function link(parent, text, href, cls) {
  const a = add(parent, "a", text, cls);
  a.href = href;
  return a;
}
const versionLabel = (r) => "v" + r.version + " · Build " + r.build;
const peers = (r) => releases.filter((other) => compatible(r, other));
const releaseURL = (r) => "#release/" + r.id;
function listReleases() {
  const matches = filterReleases(releases, {
    app: $("search-app").value, platform: $("search-platform").value,
    version: $("search-version").value, date: $("search-date").value,
  });
  const list = $("releases");
  list.replaceChildren();
  $("count").textContent = matches.length + (matches.length === 1 ? " release" : " releases");
  $("empty").hidden = matches.length !== 0;
  $("demo-note").hidden = !matches.some((r) => r.sourcePR === null);
  for (const r of matches) {
    const row = add(list, "li", "");
    const open = link(row, "", releaseURL(r), "open-release");
    const icon = add(open, "span", r.name.slice(0, 1), "monogram");
    icon.setAttribute("aria-hidden", "true");
    if (r.app.charCodeAt(0) % 2) icon.classList.add("sand");
    const title = add(open, "span", "");
    add(title, "strong", r.name);
    add(title, "small", r.platform + " · " + r.app);
    const build = add(open, "span", "");
    add(build, "strong", "v" + r.version);
    add(build, "small", "Build " + r.build);
    const date = add(open, "span", "");
    add(date, "small", "Reviewed");
    add(date, "time", r.reviewed);
    add(open, "span", isMaskingStudy(r) ? "Self-test" : r.sourcePR === null ? "Demo" : "Editorial", "source");
    add(open, "span", "View review →", "read");
    const other = peers(r)[0];
    if (other) {
      const compare = link(row, "Compare with v" + other.version, releaseURL(r) + "/" + other.id, "compare");
      compare.setAttribute("aria-label", "Compare " + r.name + " " + versionLabel(r) + " with " + versionLabel(other));
    }
  }
}
filters.oninput = listReleases;
filters.onsubmit = (event) => event.preventDefault();
$("clear-filters").onclick = () => {
  filters.reset();
  listReleases();
  $("search-app").focus();
};
listReleases();

function showRelease(rows) {
  const [first, second] = rows;
  const masking = isMaskingStudy(first);
  const panel = $("release");
  panel.replaceChildren();
  link(panel, "← Back to catalogue", "#home");
  add(panel, "div", first.platform + " · " + (second ? "Release comparison" : "Release review"), "overline");
  add(panel, "h1", first.name).id = "release-title";
  if (masking) {
    add(panel, "h2", second ? "Version 1.0.2 blocked all 12 multiline reads in this test" :
      "What happens when a value starts on the next line?");
    const note = add(panel, "div", "", "notice");
    add(note, "strong", "Publisher self-test · HGA maintainers");
    add(note, "p", "We tested the Desktop plugin’s inspect command with synthetic markers. " +
      "“Returned” means the marker appeared in local output. We did not test transmission or use real secrets.");
    add(note, "strong", "This test cannot establish that all secrets are protected or that a build is safe.");
  }
  if (first.sourcePR === null)
    add(panel, "p", "Demo · Fictional app. All observations, claims and measurements are simulated.", "notice");
  const controls = add(panel, "div", "", "choices");
  if (second) link(controls, "View " + versionLabel(first) + " alone", releaseURL(first));
  for (const other of peers(first)) {
    if (other !== second) link(controls, "Compare with " + versionLabel(other), releaseURL(first) + "/" + other.id);
  }
  if (!controls.children.length) add(controls, "p", "No other compatible release is available.");
  if (!masking) add(panel, "p", "Unknown means there is no evidence for that item." +
    (second ? " Highlighted rows show different reported values, including gaps in evidence." : ""));

  const table = add(panel, "table", "");
  table.createCaption().textContent = first.name + " · " + first.platform;
  if (masking) {
    table.className = "masking";
    const row = table.createTBody().insertRow();
    add(row, "th", "Multiline result").scope = "row";
    for (const r of rows) add(row, "td", maskingSummary(r));
  }
  const head = table.createTHead().insertRow();
  add(head, "th", "Evidence").scope = "col";
  for (const r of rows) {
    const cell = add(head, "th", "");
    cell.scope = "col";
    link(cell, "v" + r.version, releaseURL(r));
    add(cell, "small", "Build " + r.build);
    add(cell, "small", "Reviewed " + r.reviewed);
  }
  for (const [label, limit, metrics] of masking ? maskingSections : sections) {
    const body = table.createTBody();
    const group = add(body.insertRow(), "th", label);
    group.scope = "rowgroup";
    group.colSpan = rows.length + 1;
    add(group, "small", limit);
    for (const [name, value] of metrics) {
      const row = body.insertRow();
      const heading = add(row, "th", name);
      heading.scope = "row";
      const values = rows.map(value);
      if (second && values[0] !== values[1]) {
        row.className = "different";
        add(heading, "small", "Differs");
      }
      for (const text of values) add(row, "td", text, text === "Unknown" ? "unknown" : "");
    }
  }
  add(panel, "h2", "Method & corrections");
  if (masking) {
    add(panel, "p", "We requested each file in full and then only its second line. " +
      "A refusal blocked the read entirely, including the requested line. It can also block harmless text.");
    add(panel, "p", "We repeated the test on macOS with packages rebuilt from source. " +
      "Both runs agreed. Counts show one run per version. Other input formats and versions remain untested here.");
    link(panel, "Reproduction steps and evidence", "https://github.com/hgahub/hga-plugins/blob/main/site/masking.md");
  } else {
    add(panel, "p", "Each review separates a source inspection, publisher answers and one runtime sample. " +
      "The source may differ from the installed build. A short test cannot establish long-term reliability.");
  }
  for (const r of rows) {
    const item = add(panel, "div", "", "references");
    add(item, "strong", versionLabel(r));
    const pr = "https://github.com/hgahub/hga-plugins/pull/";
    if (masking) {
      link(item, "Source commit", "https://github.com/hgahub/hga-plugins/commit/" + studyCommit(r));
      add(item, "code", "ZIP SHA-256 " + maskingResults[r.version].sha256);
    }
    if (r.sourcePR) link(item, masking ? "Build history" : "Review notes", pr + r.sourcePR);
    if (r.correctionPR) link(item, "Correction history", pr + r.correctionPR);
    else add(item, "span", "No corrections recorded");
    const subject = encodeURIComponent("Catalogue correction " + r.id);
    link(item, "Suggest a correction by email", "mailto:hga.posta@gmail.com?subject=" + subject);
  }
  add(panel, "small", "Please reference only public details. Sending email reveals your address.");
}

function route() {
  zip.value = "";
  result.textContent = "";
  $("zip-check").open = false;
  $("survey").reset();
  updateReply();
  const hash = location.hash;
  let page = "invalid";
  try {
    if (!hash || hash === "#home") page = "home";
    else if (hash.startsWith("#release/")) {
      const rows = selection(hash);
      if (rows) {
        showRelease(rows);
        page = "release";
      }
    } else if (["#share", "#method", "#install", "#limits", "#respond"].includes(hash)) page = hash.slice(1);
    else {
      if (hash === "#example")
        display(
          [
            2,
            "Tiny App",
            "demo",
            "2026-12-12",
            "1.5.0",
            "+?++++++--++",
            {
              purpose: 0,
              categories: 0,
              recipients: 0,
              consent: 0,
              marketing: 0,
              partners: 0,
              retention: 1,
              export: 3,
              erasure: 3,
              deletion: 1,
              uninstall: 2,
            },
            0,
            null,
            null,
            null,
          ],
          "Example · local task list",
        );
      else if (hash === "#preview" && draft) display(draft, "Private preview");
      else display(decode(hash), "Shared review");
      page = "reader";
    }
  } catch {
    page = "invalid";
  }
  for (const section of document.querySelectorAll("main > section")) section.hidden = section.id !== page;
  $("main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
$("builder").oninput = () => {
  draft = undefined;
};
$("builder").onsubmit = async (event) => {
  event.preventDefault();
  $("error").textContent = "";
  const file = $("file").files[0];
  if (!file || file.size > 5000000) {
    $("error").textContent = "Select an HGA JSON file up to 5 MB.";
    return;
  }
  try {
    const report = JSON.parse(await file.text());
    if (file !== $("file").files[0] || location.hash !== "#share") return;
    const run = measurement();
    const platform = $("platform").selectedIndex;
    const build = $("build").value.trim() || null;
    const error = measurementError(run, platform, build);
    if (error) {
      $("error").textContent = error;
      return;
    }
    draft = projectV2(report, {
      name: $("name").value.trim(),
      version: $("version").value.trim(),
      platform,
      build,
      declared: $("declared").value || null,
      answers: Object.fromEntries(selects.map(([key, select]) => [key, select.selectedIndex])),
      run,
    });
    location.hash = "preview";
  } catch {
    $("error").textContent =
      "Check the schema 1 HGA JSON, app name and dates. Use letters, numbers, dots, underscores or dashes for the version and build ID.";
  }
};
$("agree").onchange = () => {
  $("copy").disabled = !$("agree").checked;
  $("url").hidden = true;
  $("feedback").textContent = "";
};
$("copy").onclick = async () => {
  if (!$("agree").checked || location.hash !== "#preview" || !draft) return;
  const url = location.origin + "/" + encode(draft);
  $("url").value = url;
  $("url").hidden = false;
  try {
    await navigator.clipboard.writeText(url);
    $("feedback").textContent = "Copied. Anyone with this link can read the disclosure.";
  } catch {
    $("url").select();
    $("feedback").textContent = "Copy the selected link to share your disclosure.";
  }
};
window.addEventListener("hashchange", route);
route();
