import assert from "node:assert/strict";

export async function snapshotCheck({ mf, script, origin, send, options, invite, key, read, github, google, now }) {
  const owner = { ...github, user_uuid: "snapshot" };
  const other = { ...google, user_uuid: "snapshot" };
  const use = async identity => {
    const config = options(identity);
    config.workers[0].config.env.METRIC_SYNC = { type: "text", value: "enabled" };
    await mf.setOptions(config);
    return mf.getD1Database("MEMBERS");
  };
  async function check(pending, status) {
    const result = await pending;
    assert.equal(result.status, status);
    assert.equal(result.headers.get("Cache-Control"), "private, no-store");
    assert.equal(result.headers.get("Access-Control-Allow-Origin"), null);
    assert.equal(result.headers.get("Location"), null);
    if (status !== 200) assert.equal(await result.text(), "");
    return result;
  }
  async function view() {
    const result = await check(send("/sync"), 200);
    assert.match(result.headers.get("Content-Security-Policy"), /form-action 'none'; connect-src 'self'/);
    const html = await result.text();
    const [, session, revision] = html.match(/data-session="([0-9a-f]{64})" data-revision="(\d+)"/);
    return { session, revision, html };
  }
  function post(device, action, body, extra) {
    return send("/sync", { method: "POST", body, headers: {
      Origin: origin, "X-HGA-Session": device.session, "X-HGA-Revision": device.revision,
      "Content-Type": "application/json", "X-HGA-Action": action, ...extra,
    } });
  }
  const save = (device, body, extra) => post(device, "save-private", body, extra);
  const first = '{"schema":1,"runs":5,"median_lead_s":null,"verified_issues":0}';
  const second = '{"schema":1,"runs":6}';
  const third = '{"schema":1,"runs":7}';
  await use(null);
  await check(send("/sync"), 403);
  const db = await use(owner);
  // D1 exec accepts a sequence of one-line statements.
  await db.exec(read("./migrations/0002_snapshot.sql").replace(/^--.*$/gm, "").trim());
  await check(send("/sync"), 403);
  await invite(owner, "almond");
  await check(send("/sync?tenant=almond"), 404);
  await check(send("/sync", { method: "OPTIONS" }), 404);
  for (const host of ["hga.duumbi.dev", "preview-hga-private-dashboard.test.workers.dev"]) {
    await check(mf.dispatchFetch("https://" + host + "/sync"), 404);
  }
  assert.match(await (await send()).text(), /href="\/sync"/);
  const a = await view();
  assert.equal(a.revision, "0");
  assert.doesNotMatch(a.html, /shared-user|shared@example|synthetic-dashboard/);
  await check(post(a, "export"), 404);
  await check(post(a, "delete", first), 400);
  await check(post(a, "export", first), 400);
  await check(send("/sync", { method: "POST", headers: { Origin: origin }, body: first }), 400);
  await check(post(a, "patterns", first), 400);
  await check(save(a, first, { Origin: "https://hga.duumbi.dev" }), 403);
  await check(save(a, first, { "X-HGA-Session": "stale" }), 403);
  await check(save(a, first, { "Content-Type": "text/plain" }), 400);
  for (const body of ["", "null", "[]", '{"schema":1}', '{"schema":2,"runs":3}', '{"schema":1,"runs":2,"runs":3}',
    ...["source", "prompt", "repo", "logs", "tenant", "user", "models", "patterns", "__proto__"]
      .map(k => JSON.stringify({ schema: 1, runs: 1, [k]: "private" })),
    ...[{}, true, -1, 0.1, 2147483648, "fake", "x".repeat(513)].map(runs => JSON.stringify({ schema: 1, runs }))]) {
    await check(save(a, body), 400);
  }
  assert.equal((await view()).revision, "0");

  await check(save(a, first), 204);
  await check(save(a, first), 204);
  const b = await view();
  assert.equal(b.revision, "1");
  assert.match(b.html, /<dd>Unknown<\/dd>/);
  assert.match(b.html, /<dd>0<\/dd>/);
  const exported = await check(post(b, "export"), 200);
  assert.match(exported.headers.get("Content-Disposition"), /^attachment/);
  assert.equal(await exported.text(), first);
  await mf.setOptions(options(owner));
  await check(send("/sync"), 404);
  await check(save(b, second), 404);
  await check(post(b, "export"), 404);
  await use({ ...owner, iat: owner.iat + 1 });
  await check(post(b, "delete"), 403);
  const device = await view();
  await check(save(device, '{"median_lead_s":null,"verified_issues":0,"runs":5,"schema":1}'), 204);
  assert.equal((await view()).revision, "1");
  await check(save(device, second), 204);
  await use(owner);
  for (const action of ["delete", "export", "save-private"]) {
    await check(post(b, action, action === "save-private" ? third : undefined), 409);
  }
  const refreshed = await view();
  assert.equal(await (await check(post(refreshed, "export"), 200)).text(), second);
  const race = await Promise.all([save(refreshed, third), save(refreshed, first)]);
  assert.deepEqual(race.map(r => r.status).sort(), [204, 409]);
  const winner = await view();
  assert.equal(await (await check(post(winner, "export"), 200)).text(), race[0].ok ? third : first);

  await use(other);
  await check(send("/sync"), 403);
  await invite(other, "cedar");
  const isolated = await view();
  assert.match(isolated.html, /No snapshot saved/);
  for (const action of ["delete", "export", "save-private"]) {
    await check(post(winner, action, action === "save-private" ? first : undefined), 403);
  }
  await check(save(isolated, second, { "X-Tenant": "almond" }), 204);
  const alternate = await view();
  await use(owner);
  await check(post(winner, "delete"), 204);
  await check(post(winner, "delete"), 204);
  await check(save(winner, first), 409);
  await check(post(await view(), "export"), 404);
  if (process.env.HGA_SITE_BROWSER === "1") {
    const { syncBrowser } = await import("./sync.browser.mjs");
    await syncBrowser(script, origin, send);
  }
  await check(save(await view(), first), 204);
  const before = await view();
  const expired = await mf.getD1Database("MEMBERS");
  await expired.prepare("UPDATE invites SET expires=? WHERE principal=?").bind(now - 1, await key(owner)).run();
  await check(send("/sync"), 403);
  await check(post(before, "export"), 403);
  await check(save(before, first), 403);
  await (await mf.getWorker()).scheduled();
  const lookup = "SELECT snapshot FROM invites WHERE principal=?";
  assert.equal(await expired.prepare(lookup).bind(await key(owner)).first(), null);
  await invite(owner, "mint");
  await check(save(before, first), 403);
  assert.equal((await view()).revision, "0");
  const token = (await (await send()).text()).match(/name="session" value="([a-f0-9]{64})"/)[1];
  const renewed = await view();
  await check(save(renewed, first), 204);
  const loggedIn = await view();
  const signOut = await send("/logout", { method: "POST", body: "session=" + token,
    headers: { Origin: origin, "Content-Type": "application/x-www-form-urlencoded" } });
  assert.equal(signOut.status, 303);
  await check(post(loggedIn, "export"), 403);
  await check(save(loggedIn, second), 403);
  await check(post(loggedIn, "delete"), 403);
  const active = await use(other);
  assert.equal(await (await check(post(alternate, "export"), 200)).text(), second);
  await active.prepare("DELETE FROM invites WHERE principal=?").bind(await key(other)).run();
  await check(post(alternate, "export"), 403);
  await check(save(alternate, first), 403);
  assert.equal(await active.prepare(lookup).bind(await key(other)).first(), null);
  await use(owner);
  console.log("Snapshot passed consent, retries, conflict, separation, export, deletion and retention");
}
