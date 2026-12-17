import { layout } from "./page.mjs";

// This is the only dashboard page with script or fetch permissions. File contents
// stay in the browser until a separate, explicit save of the previewed values.
export function syncPage(nonce, row, marker, fields, data) {
  const expiry = new Date(row.expires * 1000).toISOString();
  const values = data && Object.keys(fields).filter(key => key in data).map(key =>
    `<div><dt>${fields[key]}</dt><dd>${data[key] ?? "Unknown"}</dd></div>`).join("");
  return layout(nonce, `<section>
    <small>Private workspace · ${row.tenant}</small>
    <h1>Metric snapshot</h1>
    <p>Save one selection for your other devices. Nothing syncs automatically or contributes to the pattern library.</p>
    <p>Access ends <time datetime="${expiry}">${expiry.slice(0, 16).replace("T", " ")} UTC</time>.
      Expired snapshots are queued for cleanup. Provider recovery copies can remain for up to 30 days.</p>
    ${data ? `<h2>Saved metrics</h2><dl>${values}</dl>
      <button id="export">Export JSON</button>
      <details><summary>Delete snapshot</summary>
        <p>Removes the saved metrics for all devices. Local files stay intact. There is no undo.</p>
        <button id="delete" class="danger">Delete saved metrics</button>
      </details>` : "<p>No snapshot saved.</p>"}
    <a href="/">Back to dashboard</a>
  </section>
  <section id="import" data-session="${marker}" data-revision="${row.revision}">
    <h2>${data ? "Replace snapshot" : "Import snapshot"}</h2>
    <p>In the offline dashboard, select one repository and open “Prepare a private snapshot”.
      Choose the downloaded JSON file here to preview it locally.</p>
    <label>Snapshot file <input id="file" type="file" accept=".json,application/json"></label>
    <p id="file-error" role="alert"></p>
    <div id="preview" hidden>
      <h2>Selected metrics</h2>
      <dl id="values"></dl>
      <label><input id="consent" type="checkbox" autocomplete="off">
        Save only these values in this private workspace. This replaces any previous selection.</label>
      <button id="save" disabled>Save once</button>
    </div>
    <p id="status" role="status"></p>
    <a id="reload" hidden href="/sync">Reload current snapshot</a>
    <noscript>Enable JavaScript to manage this snapshot.</noscript>
  </section>
  <script nonce="${nonce}">
  const fields = ${JSON.stringify(fields)};
  ${client}
  </script>`);
}

const client = String.raw`
const byId = id => document.getElementById(id);
const file = byId("file");
const consent = byId("consent");
const save = byId("save");
let selection;
file.onchange = async () => {
  selection = null;
  byId("preview").hidden = true;
  byId("file-error").textContent = "";
  consent.checked = false;
  save.disabled = true;
  const source = file.files[0];
  if (!source) return;
  try {
    if (source.size > 512) throw Error();
    const text = await source.text();
    if (source !== file.files[0]) return;
    const input = JSON.parse(text);
    if (input?.schema !== 1 || JSON.stringify(input) !== text) throw Error();
    const chosen = Object.keys(input).filter(key => key !== "schema");
    if (!chosen.length) throw Error();
    const clean = { schema: 1 };
    const list = byId("values");
    list.replaceChildren();
    for (const key of chosen) {
      const n = input[key];
      if (!Object.hasOwn(fields, key) ||
          (n !== null && (!Number.isInteger(n) || n < 0 || n > 2147483647))) throw Error();
      const row = document.createElement("div");
      const name = document.createElement("dt");
      name.textContent = fields[key];
      const value = document.createElement("dd");
      value.textContent = n ?? "Unknown";
      row.append(name, value);
      list.append(row);
      clean[key] = n;
    }
    selection = JSON.stringify(clean);
    byId("preview").hidden = false;
  } catch {
    byId("file-error").textContent = "Choose a compact HGA snapshot. No data was sent.";
  }
};
consent.onchange = () => { save.disabled = !consent.checked || !selection; };

async function submit(action) {
  if (action === "save-private" && (!consent.checked || !selection)) return;
  const { session, revision } = byId("import").dataset;
  const headers = { "X-HGA-Action": action, "X-HGA-Session": session, "X-HGA-Revision": revision };
  const options = { method: "POST", headers, mode: "same-origin", redirect: "error", cache: "no-store" };
  if (action === "save-private") {
    headers["Content-Type"] = "application/json";
    options.body = selection;
  }
  for (const el of document.querySelectorAll("input,button")) el.disabled = true;
  const status = byId("status");
  try {
    const response = await fetch("/sync", options);
    if (response.status === 409) {
      status.textContent = "Another device changed this snapshot. Reload and compare before choosing your file again.";
    } else if (action === "export" && response.status === 200 && response.headers.get("Content-Type") === "application/json") {
      const link = document.createElement("a");
      link.download = "hga-metrics.json";
      link.href = URL.createObjectURL(await response.blob());
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      for (const el of document.querySelectorAll("input,button")) el.disabled = false;
      save.disabled = !consent.checked || !selection;
      return;
    } else if (response.status === 204) {
      location.replace("/sync");
      return;
    } else {
      status.textContent = "Request refused. Check your invitation and reload.";
    }
  } catch {
    status.textContent = "Result unknown. Reload to check the saved snapshot before retrying.";
  }
  byId("reload").hidden = false;
  status.scrollIntoView({ block: "nearest" });
}
save.onclick = () => submit("save-private");
if (byId("export")) {
  byId("export").onclick = () => submit("export");
  byId("delete").onclick = () => submit("delete");
}
`;
