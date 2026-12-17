"use strict";

const $ = id => document.getElementById(id);
const snapshot = JSON.parse($("snapshot").textContent);
const periods = snapshot.periods;
let selected = periods[0];
const number = n => n == null ? "Unknown" : n.toLocaleString("en-US");
const percent = n => n == null ? "Unknown" : number(n * 100) + "%";
const usd = n => n == null ? "Unknown" : "$" + n.toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 6});
const ratio = (count, total) => number(count) + " / " + number(total);
function duration(seconds) {
  if (seconds == null) return "Unknown";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds % 3600 / 60);
  return [hours && hours + "h", minutes && minutes + "m", seconds % 60 && seconds % 60 + "s"].filter(Boolean).join(" ") || "0s";
}

function add(parent, tag, text, cls) {
  const child = document.createElement(tag);
  if (text != null) child.textContent = text;
  if (cls) child.className = cls;
  parent.append(child);
  return child;
}

function tile(label, value, caption, color) {
  const card = add($("tiles"), "article");
  add(card, "div", label, "label").style.setProperty("--accent", color);
  add(card, "strong", value);
  add(card, "small", caption);
}

function stat(id, name, value) {
  const row = add($(id), "div", null, "row");
  add(row, "span", name);
  add(row, "b", value);
}

function breakdown(id, entries, total) {
  if (!entries.length) add($(id), "p", "Unknown", "note");
  for (const [label, count] of entries) {
    const row = add($(id), "div", null, "barlabel");
    add(row, "span", label);
    add(row, "b", ratio(count, total));
    add(add($(id), "div", null, "track"), "i").style.width = count / total * 100 + "%";
  }
}

function outcomes(d) {
  const track = add($("status"), "div", null, "track");
  const legend = add($("status"), "div", null, "legend");
  for (const [name, count, color] of [
    ["Finished", d.finished, "#08796d"], ["Other records", d.recorded - d.finished, "#687abb"],
    ["Aborted", d.aborted, "#df8649"], ["Open", d.open, "#a9b5b9"],
  ]) {
    const bar = add(track, "i");
    bar.style.width = count / d.runs * 100 + "%";
    bar.style.background = color;
    const label = add(legend, "span");
    add(label, "i").style.background = color;
    label.append(name + " " + number(count));
  }
  stat("quality", "Abort rate", percent(d.abort_rate) + " · " + ratio(d.aborted, d.closed));
  stat("quality", "First pass", percent(d.first_pass_rate) + " · " + number(d.first_pass_observations) + " observed");
  stat("quality", "Extra done-review rounds", number(d.rework_rounds) + " · " + number(d.rework_count) + " observed");
  stat("quality", "Known verification", ratio(d.verification_count, d.recorded) + " records");
}

// Build a new record from the selected aggregate. Never serialize the source row.
function transfer(d) {
  const choices = $("choices");
  choices.replaceChildren();
  $("save").disabled = true;
  $("save").onclick = null;
  if (!d?.runs || !d.repo || d.repo === "(all)") {
    $("preview").textContent = "Select one named repository to continue.";
    return;
  }
  const fields = [
    ["runs", "Total runs", d.runs],
    ["median_lead_s", "Median lead time in seconds", d.median_lead_s],
    ["verified_issues", "Verified issues", d.verified_issues],
    ["multiple_reviews", "Runs with two or more review rounds", d.review_count ? d.multiple_reviews : null],
  ].map(([key, title, value]) => {
    const label = add(choices, "label");
    const input = add(label, "input");
    input.type = "checkbox";
    input.disabled = value !== null && (!Number.isSafeInteger(value) || value < 0 || value > 2147483647);
    label.append(" " + title + " · " + (input.disabled ? "Unavailable" : number(value)));
    input.addEventListener("change", preview);
    return { key, value, input };
  });
  function preview() {
    const data = { schema: 1 };
    for (const { key, value, input } of fields) {
      if (input.checked && !input.disabled) data[key] = value;
    }
    const empty = Object.keys(data).length === 1;
    $("preview").textContent = empty ? "Choose at least one metric." : JSON.stringify(data, null, 2);
    $("save").disabled = empty;
    $("save").onclick = () => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
      link.download = "hga-metrics.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
  }
  preview();
}

function draw() {
  const repo = $("repo").value;
  const d = selected.lines.find(row => row.repo === repo);
  const dates = [selected.since || selected.lines[0].first_date, selected.until].filter(Boolean).join(" – ");
  $("period").textContent = [dates, number(d?.runs ?? 0) + " runs"].filter(Boolean).join("  ·  ");
  $("results").hidden = !d?.runs;
  $("empty").hidden = !$("results").hidden;
  transfer(d);
  for (const button of $("ranges").children) {
    button.setAttribute("aria-pressed", String(button.value === String(selected.days)));
  }
  if (!d?.runs) return;
  for (const id of ["tiles", "hist", "status", "quality", "models", "effort", "costs"]) $(id).replaceChildren();
  tile("Total runs", number(d.runs), number(d.recorded) + " recorded · " + number(d.open) + " open", "#7ee3ca");
  tile("Median lead", duration(d.median_lead_s), "P90 " + duration(d.p90_lead_s), "#249688");
  tile("Verified issues", number(d.verified_issues), d.observed_issues ? "Of " + number(d.observed_issues) + " assessed issues" : "No assessed issues", "#687abb");
  tile("Rework rate", percent(d.rework_rate), d.review_count ? ratio(d.multiple_reviews, d.review_count) + " reviews with 2+ rounds" : "No review counts", "#df8649");

  $("lead").textContent = ratio(d.lead_count, d.recorded) + " records with measured time";
  $("hist").hidden = !d.lead_count;
  const bins = ["<15m", "15–30m", "30–60m", "1–2h", "2–4h", "4h+"];
  d.lead_bins.forEach((value, i) => {
    const bin = add($("hist"), "div", null, "bin");
    bin.style.height = 80 * value / Math.max(1, ...d.lead_bins) + "%";
    add(bin, "span", bins[i]);
    add(bin, "b", number(value));
  });
  outcomes(d);
  $("modelCount").textContent = ratio(d.model_count, d.recorded) + " records with observed models";
  breakdown("models", d.models, d.recorded);
  for (const [title, entries, total] of [
    ["Planned · records", d.planned, d.recorded], ["Observed · Astra launches", d.observed, d.launches],
  ]) {
    if (!total) {
      add($("effort"), "p", title + " · No observations", "note");
      continue;
    }
    const known = entries.reduce((sum, item) => sum + item[1], 0);
    add($("effort"), "p", title + " · " + ratio(known, total) + " known", "note");
    breakdown("effort", entries, total);
  }
  stat("costs", "Recorded tokens", number(d.total_tokens));
  stat("costs", "With token counts", ratio(d.token_count, d.recorded) + " records");
  stat("costs", "Complete estimates", ratio(d.cost_count, d.runs) + " runs");
  stat("costs", "Per verified issue", usd(d.cost_per_verified_issue_usd_est));
  stat("costs", "Priced token subtotal", usd(d.api_cost_usd_est));
  stat("costs", "With priced tokens", ratio(d.priced_count, d.recorded) + " records");
  $("costNote").textContent = "The subtotal includes only priced tokens." +
    (snapshot.unpriced ? " Some models in the export have no price." : "") +
    (d.cost_per_verified_issue_usd_est == null ? " Coverage or verification is insufficient for a per-issue estimate." : "");
}

$("stamp").textContent = "HGA  /  Generated " + snapshot.created + "  ·  Metrics schema " + snapshot.schema;
$("skipped").hidden = !snapshot.skipped;
for (const row of periods[0].lines) {
  add($("repo"), "option", row.repo === "(all)" ? "All repositories" : row.repo || "Unknown").value = row.repo;
}
$("repo").addEventListener("change", draw);
for (const period of periods) {
  const button = add($("ranges"), "button", period.days ? period.days + " days" : "All dates");
  button.value = String(period.days);
  button.addEventListener("click", () => { selected = period; draw(); });
}
draw();
