// Only query snapshots produced by prepare.mjs. Importing the browser catalogue
// here would validate dates against the Worker's startup clock before a request.

const slug = /^[a-z0-9][a-z0-9-]{0,47}$/;
const page = { limit: /^(?:[1-9]|10)$/, offset: /^(?:0|[1-9][0-9]{0,3})$/ };
const patterns = { ...page, platform: slug, check_id: /^[a-z][a-z0-9._-]{0,63}$/, build_system: slug };
const reviews = { ...page, app: slug, platform: /^[A-Za-z]{1,24}$/, version: /^[A-Za-z0-9][A-Za-z0-9.+_-]{0,23}$/,
  date: /^\d{4}-\d{2}-\d{2}$/ };

function filters(params, allowed) {
  const values = {};
  for (const [key, value] of params) {
    if (!Object.hasOwn(allowed, key) || Object.hasOwn(values, key) || !allowed[key].test(value)) return null;
    values[key] = value;
  }
  if (values.date && (!Number.isFinite(Date.parse(values.date)) ||
      new Date(values.date).toISOString().slice(0, 10) !== values.date)) return null;
  return values;
}

const invalid = { status: 400, error: "invalid_query" };
const absent = { status: 404, error: "not_found" };

function paginate(rows, { limit = "5", offset = "0" }) {
  const end = Number(offset) + Number(limit);
  return { items: rows.slice(Number(offset), end), next_offset: end < rows.length ? end : null };
}

function current(r, day) {
  return (r.valid_from ?? r.reviewed) <= day && day < r.expires_on &&
    (r.withdrawn_on === null || day < r.withdrawn_on);
}

export function queryV1(url, snapshot, day) {
  const { pathname, searchParams } = url;
  if (snapshot.schema !== 1) throw Error("Unknown snapshot");
  if (pathname === "/v1/patterns") {
    const f = filters(searchParams, patterns);
    if (!f) return invalid;
    return paginate(snapshot.patterns.filter((r) => current(r, day) &&
      ["check_id", "platform", "build_system"].every((key) => !f[key] || f[key] === r.applicability[key])), f);
  }
  if (pathname === "/v1/reviews") {
    const f = filters(searchParams, reviews);
    if (!f) return invalid;
    // The browser supports free text. Only accept exact public app IDs here.
    const rows = snapshot.reviews.filter((r) => current(r, day) && (!f.app || f.app === r.app) &&
      (!f.platform || f.platform === r.platform) && (!f.version || f.version === r.version) &&
      (!f.date || f.date === r.reviewed));
    return paginate(rows, f);
  }
  if (pathname === "/v1/compare") {
    const f = filters(searchParams, { from: slug, to: slug });
    if (!f?.from || !f.to || f.from === f.to) return invalid;
    const [from, to] = [f.from, f.to].map((id) => snapshot.reviews.find((r) => r.id === id && current(r, day)));
    if (!from || !to || from.app !== to.app || from.platform !== to.platform ||
        from.evidence.kind !== to.evidence.kind) return absent;
    return { from, to, returned_delta: to.evidence.multiline.returned - from.evidence.multiline.returned };
  }
  const match = /^\/v1\/(patterns|evidence)\/([^/]+)$/.exec(pathname);
  if (!match) return absent;
  if (searchParams.size || !slug.test(match[2])) return invalid;
  const rows = match[1] === "patterns" ? snapshot.patterns : snapshot.reviews;
  const item = rows.find((r) => r.id === match[2] && current(r, day));
  return item ? { item } : absent;
}
