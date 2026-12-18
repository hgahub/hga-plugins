// Dedicated Pages project. Never expose a preview, the API, or another site's challenge.
const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
const empty = (status) => new Response(null, { status, headers });

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.origin !== "https://mcp.duumbi.dev" || url.search) return empty(404);
    if (url.pathname === "/.well-known/openai-apps-challenge" && request.method === "GET") {
      const token = env.OPENAI_APPS_CHALLENGE;
      if (typeof token !== "string" || !/^[A-Za-z0-9._~-]{1,512}$/.test(token)) return empty(404);
      return new Response(token, { headers: { ...headers, "Content-Type": "text/plain; charset=utf-8" } });
    }
    if (url.pathname !== "/mcp") return empty(404);
    try {
      return await env.EVIDENCE.fetch(request);
    } catch {
      return empty(503);
    }
  },
};
