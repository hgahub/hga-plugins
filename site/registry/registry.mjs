// One small, private pilot registry. Only trusted maintainer configuration grants release rights.
import { encode, isDisclosureName, platforms } from "../public/disclosure.mjs";

const day = 86_400_000;
const maxAge = 90 * day;
const submissionWindow = 60_000;
const slug = /^[a-z0-9][a-z0-9.-]{0,62}$/;
const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
const proofKeys = [
  "id",
  "publisher",
  "app",
  "name",
  "platform",
  "version",
  "build",
  "artifactSha256",
  "verifiedAt",
  "expiresAt",
];

function exact(value, keys) {
  return (
    value !== null &&
    typeof value === "object" &&
    !Array.isArray(value) &&
    Object.keys(value).length === keys.length &&
    keys.every((key) => Object.hasOwn(value, key))
  );
}

class Refusal extends Error {
  constructor(status) {
    super();
    this.status = status;
  }
}
function requireThat(condition, status = 400) {
  if (!condition) throw new Refusal(status);
}

// PUBLICATION_TRUST is a secret containing reviewed proofs and SHA-256 digests of random bearer tokens.
// Validate the whole snapshot before using it. A bad configuration must not trigger destructive cleanup.
function trust(env) {
  const { credentials, proofs } = JSON.parse(env.PUBLICATION_TRUST);
  const actors = new Map(Object.entries(credentials));
  const digests = [...actors.values()];
  requireThat(
    actors.has("moderator") &&
      digests.every((d) => typeof d === "string" && /^[a-f0-9]{64}$/.test(d)) &&
      new Set(digests).size === digests.length,
    503,
  );
  requireThat(Array.isArray(proofs) && proofs.length <= 50, 503);
  const grants = new Map();
  const apps = new Map();
  const releases = new Set();
  for (const proof of proofs) {
    requireThat(exact(proof, proofKeys), 503);
    const { id, publisher, app, name, platform, version, build, verifiedAt, expiresAt } = proof;
    const release = JSON.stringify([app, platform, version, build]);
    requireThat(
      [id, publisher, app].every((v) => typeof v === "string" && slug.test(v)) &&
        !["moderator", "reader", "system"].includes(publisher) &&
        actors.has(publisher) &&
        !grants.has(id) &&
        !releases.has(release) &&
        (!apps.has(app) || apps.get(app) === publisher) &&
        isDisclosureName(name) &&
        Number.isInteger(platform) &&
        platform > 0 &&
        platform < platforms.length &&
        [version, build].every((v) => typeof v === "string" && /^[a-zA-Z0-9._+-]{1,24}$/.test(v)) &&
        typeof proof.artifactSha256 === "string" &&
        /^[a-f0-9]{64}$/.test(proof.artifactSha256) &&
        Number.isSafeInteger(verifiedAt) &&
        Number.isSafeInteger(expiresAt) &&
        verifiedAt < expiresAt &&
        expiresAt - verifiedAt <= maxAge,
      503,
    );
    grants.set(id, Object.fromEntries(proofKeys.map((key) => [key, proof[key]])));
    releases.add(release);
    apps.set(app, publisher);
  }
  return { actors, grants };
}

async function actorFor(request, actors) {
  const header = request.headers.get("authorization");
  if (header === null) return null;
  const match = /^Bearer ([a-f0-9]{64})$/.exec(header);
  requireThat(match, 401);
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(match[1]));
  const digest = Array.from(new Uint8Array(bytes), (x) => x.toString(16).padStart(2, "0")).join("");
  for (const [actor, expected] of actors) if (expected === digest) return actor;
  throw new Refusal(401);
}

// Never persist an incoming body. Decode only a small, bounded JSON command.
async function bodyOf(request) {
  requireThat(request.headers.get("content-type")?.split(";")[0].trim() === "application/json", 415);
  requireThat(request.body);
  const bytes = new Uint8Array(4096);
  let length = 0;
  for await (const chunk of request.body) {
    requireThat(length + chunk.length <= bytes.length, 413);
    bytes.set(chunk, length);
    length += chunk.length;
  }
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, length)));
  } catch {
    throw new Refusal(400);
  }
}

function validateSubmission(input, proof) {
  requireThat(exact(input, ["proof", "consent", "disclosure", "replaces"]) && input.consent === true);
  const data = input.disclosure;
  try {
    encode(data); // Reuse the complete v2 field, type and length allowlist on the server.
  } catch {
    throw new Refusal(400);
  }
  requireThat(
    data[0] === 2 &&
      data[1] === proof.name &&
      data[2] === proof.version &&
      data[7] === proof.platform &&
      data[8] === proof.build,
  );
}

function audit(kv, proof, item, action, actor, now) {
  const key = "event:" + now + ":" + crypto.randomUUID();
  kv.put(key, {
    at: now,
    proof: proof.id,
    publisher: proof.publisher,
    app: proof.app,
    version: proof.version,
    platform: proof.platform,
    build: proof.build,
    revision: item.id,
    replaces: item.replaces,
    action,
    actor,
  });
}

function sweep(kv, grants, now) {
  for (const [key, record] of kv.list({ prefix: "release:" })) {
    const { proof, current, pending } = record;
    const revoked = grants && JSON.stringify(grants.get(proof.id)) !== JSON.stringify(proof);
    if (revoked || now >= proof.expiresAt || now < proof.verifiedAt) {
      for (const item of [current, pending]) {
        if (item) audit(kv, proof, item, "proof-ended", "system", now);
      }
      kv.delete(key);
    } else if (pending && now >= pending.submittedAt + 7 * day) {
      audit(kv, proof, pending, "pending-expired", "system", now);
      if (current) kv.put(key, { ...record, pending: null });
      else kv.delete(key);
    }
  }
  for (const [key, times] of kv.list({ prefix: "quota:" })) {
    if (times.every((at) => now >= at + submissionWindow)) kv.delete(key);
  }
  for (const [key, event] of kv.list({ prefix: "event:" })) {
    if (now < event.at + maxAge) break; // keys start with the 13-digit epoch time
    kv.delete(key);
  }
}

function published({ proof, current }) {
  return {
    id: current.id,
    replaces: current.replaces,
    publishedAt: current.publishedAt,
    proof,
    independentReview: "unknown",
    disclosure: current.disclosure,
  };
}

function submit(kv, grants, actor, input, now) {
  const proof = grants.get(input?.proof);
  requireThat(proof && actor === proof.publisher && now >= proof.verifiedAt && now < proof.expiresAt, 403);
  validateSubmission(input, proof);
  const key = "release:" + proof.id;
  const record = kv.get(key) ?? { proof, current: null, pending: null };
  requireThat(!record.pending && input.replaces === (record.current?.id ?? null), 409);

  // Charge only accepted revisions, atomically with the release and its audit event.
  const quota = "quota:" + actor;
  const recent = (kv.get(quota) ?? []).filter((at) => now < at + submissionWindow);
  requireThat(recent.length < 5, 429);
  kv.put(quota, [...recent, now]);
  const pending = {
    id: crypto.randomUUID(),
    replaces: input.replaces,
    submittedAt: now,
    disclosure: input.disclosure,
  };
  kv.put(key, { ...record, pending });
  audit(kv, proof, pending, "consented-submission", actor, now);
  return { id: pending.id, state: "pending" };
}

const feedback = ["correction", "privacy", "impersonation", "abuse"];
function change(kv, record, id, action, actor, body, now) {
  const { proof, current, pending } = record;
  const key = "release:" + proof.id;
  const item = current?.id === id ? current : pending;
  if (action === "feedback") {
    requireThat(item === current, 404);
    requireThat(exact(body, ["reason"]) && feedback.includes(body.reason));
    // At most one event per reason per revision. No reporter identifiers or free text.
    if (!item.flags.includes(body.reason)) {
      item.flags.push(body.reason);
      kv.put(key, record);
      audit(kv, proof, item, body.reason, "reader", now);
    }
    return { state: "received" };
  }
  requireThat(exact(body, []));
  if (action === "withdraw") {
    requireThat(actor === proof.publisher, 403);
  } else {
    requireThat(actor === "moderator", 403);
  }
  if (action === "approve") {
    requireThat(item === pending && item.replaces === (current?.id ?? null), 409);
    if (current) audit(kv, proof, current, "superseded", actor, now);
    kv.put(key, { proof, current: { ...item, publishedAt: now, flags: [] }, pending: null });
  } else if (action === "reject" || (action === "withdraw" && item === pending)) {
    requireThat(item === pending, 409);
    if (current) kv.put(key, { ...record, pending: null });
    else kv.delete(key);
  } else if (action === "remove" || action === "withdraw") {
    requireThat(item === current, 409);
    if (pending) audit(kv, proof, pending, "cancelled", actor, now);
    kv.delete(key);
  } else if (action === "dismiss") {
    requireThat(item === current && current.flags.length > (current.dismissed ?? 0), 409);
    current.dismissed = current.flags.length;
    kv.put(key, record);
  } else throw new Refusal(404);
  audit(kv, proof, item, action, actor, now);
  return { id, action };
}

function dispatch(kv, grants, method, path, actor, body, now) {
  if (method === "POST" && path === "/submissions") return submit(kv, grants, actor, body, now);
  const records = Array.from(kv.list({ prefix: "release:" }), ([, record]) => record);
  if (method === "GET") {
    if (path === "/reports") return records.filter((r) => r.current).map(published);
    if (path === "/moderation") {
      requireThat(actor === "moderator", 403);
      return records.filter((r) => r.pending || r.current.flags.length > (r.current.dismissed ?? 0));
    }
    if (path === "/history") {
      requireThat(actor, 403);
      return Array.from(kv.list({ prefix: "event:" }), ([, event]) => event).filter(
        (event) => actor === "moderator" || event.publisher === actor,
      );
    }
  }
  const [, resource, id, action, extra] = path.split("/");
  requireThat(resource === "reports" && uuid.test(id) && extra === undefined, 404);
  const record = records.find((r) => r.current?.id === id || r.pending?.id === id);
  requireThat(record, 404);
  if (method === "GET") {
    requireThat(action === undefined && record.current?.id === id, 404);
    return published(record);
  }
  return change(kv, record, id, action, actor, body, now);
}

function response(data, status = 200) {
  return Response.json(data, {
    status,
    headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" },
  });
}

export function prune(storage, env, now = Date.now()) {
  // Keep the retention clock running even during a lockout or credential rotation.
  // An unreadable trust configuration cannot revoke earlier proofs by itself.
  let grants;
  try {
    grants = trust(env).grants;
  } catch {
    grants = null;
  }
  storage.transactionSync(() => sweep(storage.kv, grants, now));
}

export async function handle(request, storage, env, clock = Date.now) {
  try {
    requireThat(env.PUBLICATION_MODE === "maintainer-reviewed-v1", 503);
    const { actors, grants } = trust(env);
    const { method } = request;
    const { pathname, search } = new URL(request.url);
    requireThat(!search);
    requireThat(method === "GET" || method === "POST", 405);
    if (method === "POST" && (pathname === "/submissions" || pathname.endsWith("/approve"))) {
      requireThat(env.PUBLICATION_INTAKE === "approved-v1", 503);
    }
    const actor = await actorFor(request, actors);
    const body = method === "POST" ? await bodyOf(request) : null;
    const now = clock();
    // Commit expiration even if the request then targets a stale revision.
    storage.transactionSync(() => sweep(storage.kv, grants, now));
    return response(
      storage.transactionSync(() => dispatch(storage.kv, grants, method, pathname, actor, body, now)),
    );
  } catch (error) {
    return response({ error: "unavailable" }, error instanceof Refusal ? error.status : 503);
  }
}
