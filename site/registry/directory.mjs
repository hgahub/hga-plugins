// Render only the registry's public /reports response. No secondary store, private routes or fragment import.
import { conflicts, fields, platforms, topics, transfers } from "../public/disclosure.mjs";
import { styles } from "./directory-style.mjs";

const unknown = "Unknown";
const escape = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

function page(title, content, status = 200) {
  const nonce = crypto.randomUUID();
  return new Response(
    `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escape(title)} · HGA App Reviews</title><style nonce="${nonce}">${styles}</style></head>
<body><header><nav><a href="/directory"><strong>HGA</strong> App Reviews</a><span>Release directory</span></nav></header>
<main>${content}</main><footer>Only current publications appear here. Reload to check for withdrawals or corrections.</footer>
</body></html>`,
    {
      status,
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "Content-Security-Policy": `default-src 'none'; style-src 'nonce-${nonce}'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`,
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, noarchive",
      },
    },
  );
}

function message(text, status) {
  return page(text, `<h1>${escape(text)}</h1><a href="/directory">Back to directory</a>`, status);
}

const release = ({ proof: p }) => `v${p.version} · Build ${p.build}`;
function listing(reports, params) {
  const term = (key) => params.get(key)?.trim() ?? "";
  const app = term("app"),
    version = term("version"),
    platform = term("platform"),
    date = term("date");
  if ((platform && !platforms.slice(1).includes(platform)) || (date && !/^\d{4}-\d{2}-\d{2}$/.test(date)))
    return message("Invalid filters", 400);
  const matches = reports.filter(
    ({ proof: p, disclosure: d }) =>
      (!app || [p.name, p.app].some((value) => value.toLowerCase().includes(app.toLowerCase()))) &&
      (!version || p.version === version) &&
      (!platform || platforms[p.platform] === platform) &&
      (!date || d[3] === date),
  );
  const options = platforms
    .slice(1)
    .map((p) => `<option${p === platform ? " selected" : ""}>${p}</option>`)
    .join("");
  const rows = matches
    .map((r) => {
      const { proof: p, disclosure: d } = r;
      return `<li><a class="item" href="/directory?release=${r.id}">
      <span><strong>${escape(p.name)}</strong><small>${escape(p.app)} · by ${escape(p.publisher)}</small></span>
      <span class="tag">${platforms[p.platform]}</span><span>${escape(release(r))}</span>
      <span><small>Reviewed</small>${d[3]}</span><b aria-hidden="true">→</b></a></li>`;
    })
    .join("");
  return page(
    "Release directory",
    `
    <div class="eyebrow">Published reviews</div><h1>Find an app</h1>
    <p>Open a release to explore its evidence or compare it with another build on the same platform.</p>
    <form action="/directory" role="search">
      <label>App name or ID<input name="app" type="search" maxlength="64" value="${escape(app)}"></label>
      <label>Platform<select name="platform"><option value="">All platforms</option>${options}</select></label>
      <label>Exact version<input name="version" maxlength="24" value="${escape(version)}"></label>
      <label>Review date<input name="date" type="date" value="${escape(date)}"></label>
      <button>Search</button>
    </form>
    <div class="bar"><h2>${matches.length} ${matches.length === 1 ? "release" : "releases"}</h2><a href="/directory">Clear filters</a></div>
    ${rows ? `<ul>${rows}</ul>` : `<p>${reports.length ? "No matching releases. Try fewer filters." : "No releases have been published."}</p>`}`,
  );
}

// Only maintainers can associate an external reproduction with this exact revision.
// A link is a reference, never a change to the independent review verdict.
function reproduction(id, links) {
  const url = links[id];
  // Browsers resolve "." and ".." path segments before navigating to the commit.
  if (
    typeof url !== "string" ||
    !/^https:\/\/github\.com\/[\w-]+\/[\w.-]+\/commit\/[a-f0-9]{40}$/.test(url) ||
    new URL(url).href !== url
  )
    return "No reproduction linked";
  return `<a href="${escape(url)}" rel="noreferrer">Independent reproduction on GitHub</a>`;
}

function summary(r, links) {
  const { proof: p, disclosure: d } = r;
  return `<article><strong>${escape(release(r))}</strong><p>${escape(p.name)} · Reviewed ${d[3]} · HGA ${d[4]}</p>
    <p>Independent review · Unknown</p>${reproduction(r.id, links)}
    <details><summary>Release proof</summary>Artifact SHA-256 <code>${p.artifactSha256}</code>
    <a href="/reports/${r.id}">Public record (JSON)</a></details>
    ${conflicts(d)
      .map((s) => `<p class="warning">${escape(s)}</p>`)
      .join("")}</article>`;
}

function evidence(records) {
  const changes = [];
  const data = records.map((r) => r.disclosure);
  const headers = records.map((r) => `<th scope="col">${escape(release(r))}</th>`).join("");
  function group(title, limit, rows) {
    const body = rows
      .map(([label, read]) => {
        const values = data.map(read);
        const changed = values.length === 2 && values[0] !== values[1];
        const anchor = "difference-" + changes.length;
        if (changed) changes.push(`<a href="#${anchor}">${escape(label)}</a>`);
        const cells = values
          .map((v) => `<td${v === unknown ? ' class="unknown"' : ""}>${escape(v)}</td>`)
          .join("");
        return `<tr${changed ? ` id="${anchor}" tabindex="-1"` : ""}><th scope="row">${escape(label)}${changed ? '<small class="change">Changed</small>' : ""}</th>${cells}</tr>`;
      })
      .join("");
    return `<section><h2>${escape(title)}</h2><p>${escape(limit)}</p>
      <table><caption>${escape(title)}</caption><thead><tr><th scope="col">Evidence</th>${headers}</tr></thead><tbody>${body}</tbody></table></section>`;
  }
  let offset = 0;
  const source = () =>
    topics
      .map(([topic, checks, limit]) =>
        group(
          "Source checks · " + topic,
          limit,
          checks.map(([, label, pass, fail]) => {
            const index = offset++;
            return [label, (d) => ({ "+": pass, "-": fail, "?": unknown })[d[5][index]]];
          }),
        ),
      )
      .join("");
  const statements = group(
    "Developer statements",
    "Answers supplied by the publisher. Missing answers remain unknown.",
    [
      ["Declared", (d) => d[9] ?? unknown],
      ...Object.entries(fields).map(([key, choices]) => [
        choices[0],
        (d) => (d[6][key] ? choices[d[6][key]] : unknown),
      ]),
    ],
  );
  const count = (key) => (d) => (d[10]?.[key] == null ? unknown : `${d[10][key]} of ${d[10].sessions}`);
  const tables =
    statements +
    group(
      "Runtime observations",
      "One developer-reported sample per release. Different samples cannot establish a trend.",
      [
        ["Measured", (d) => d[10]?.date ?? unknown],
        ["Network activity", (d) => transfers[d[10]?.transfer ?? 0]],
        ["Sessions with a crash", count("crashed")],
        ["Sessions with a freeze", count("unresponsive")],
      ],
    ) +
    source();
  if (records.length === 1) return tables;
  return `<aside><strong>${changes.length ? "Differences in reported evidence" : "No differences in the evidence tables"}</strong>
    ${changes.length ? `<p>${changes.join(" · ")}</p><small>A change in available evidence may reflect what was checked, even if the app stayed the same.</small>` : ""}</aside>${tables}`;
}

function detail(reports, id, compare, links) {
  const current = reports.find((r) => r.id === id);
  if (!current) return message("Release unavailable", 404);
  const p = current.proof;
  const peers = reports.filter(
    (r) =>
      r.id !== id &&
      r.proof.app === p.app &&
      r.proof.publisher === p.publisher &&
      r.proof.platform === p.platform,
  );
  const other = peers.find((r) => r.id === compare);
  if (compare && !other) return message("Comparison unavailable", 404);
  const records = other ? [current, other] : [current];
  return page(
    p.name,
    `
    <a href="/directory">← All releases</a><h1>${escape(p.name)}</h1>
    <p>${escape(p.app)} · ${platforms[p.platform]} · Published by ${escape(p.publisher)}</p>
    ${
      peers.length
        ? `<form action="/directory" class="compare">
      <input type="hidden" name="release" value="${id}">
      <label>Compare ${escape(release(current))} with<select name="compare" required>
      ${peers.map((r) => `<option value="${r.id}"${r === other ? " selected" : ""}>${escape(release(r))} · ${r.disclosure[3]}</option>`).join("")}</select></label>
      <button>Compare</button>${other ? `<a href="/directory?release=${id}">Single release</a>` : ""}</form>`
        : "<p>No other published release on this platform.</p>"
    }
    <div class="cards">${records.map((r) => summary(r, links)).join("")}</div>
    <p>Proof covers release control only. The reviewed source may differ from the installed build. Unknown means evidence is missing.</p>
    ${evidence(records)}`,
  );
}

export async function directory(registry, url, references) {
  const params = url.searchParams;
  const detailView = params.has("release");
  const keys = detailView ? ["release", "compare"] : ["app", "version", "platform", "date"];
  if (Array.from(params.keys()).length > keys.length) return message("Invalid filters", 400);
  for (const [k, v] of params) {
    if (!keys.includes(k) || v.length > 128 || params.getAll(k).length !== 1)
      return message("Invalid filters", 400);
  }
  // One anonymous, fresh snapshot for both sides. Never forward cookies, credentials or search terms.
  let reports;
  try {
    const response = await registry.fetch(new URL("/reports", url.origin).href);
    if (!response.ok) return message("Directory unavailable", 503);
    reports = await response.json();
  } catch {
    return message("Directory unavailable", 503);
  }
  reports.sort((a, b) => b.disclosure[3].localeCompare(a.disclosure[3]) || b.publishedAt - a.publishedAt);
  if (!detailView) return listing(reports, params);
  return detail(reports, params.get("release"), params.get("compare"), references ?? {});
}
