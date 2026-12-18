import { queryV1 } from "./query.mjs";

function reply({ status = 200, ...body }, headers = {}) {
  return Response.json({ schema: 1, ...body }, { status, headers: {
    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...headers,
  } });
}

export async function serve(request, limiter, snapshot) {
  try {
    const key = request.headers.get("CF-Connecting-IP");
    if (!key) throw Error("No edge identity");
    const { success } = await limiter.limit({ key });
    if (success === false) return reply({ status: 429, error: "rate_limited" }, { "Retry-After": "60" });
    if (success !== true) throw Error("No quota decision");
    if (request.method !== "GET")
      return reply({ status: 405, error: "read_only" }, { Allow: "GET" });
    if (request.url.length > 512) return reply({ status: 414, error: "uri_too_long" });
    if (request.body !== null || request.headers.has("Authorization") || request.headers.has("Cookie"))
      return reply({ status: 400, error: "invalid_query" });
    return reply(queryV1(new URL(request.url), snapshot, new Date().toISOString().slice(0, 10)));
  } catch {
    return reply({ status: 503, error: "unavailable" });
  }
}
