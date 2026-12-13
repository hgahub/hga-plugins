import { directory } from "./directory.mjs";
import { DurableObject } from "cloudflare:workers";
import { handle, prune } from "./registry.mjs";

export class Registry extends DurableObject {
  fetch(request) {
    return handle(request, this.ctx.storage, this.env);
  }
  cleanup() {
    prune(this.ctx.storage, this.env);
  }
}

export default {
  fetch(request, env) {
    if (env.PUBLICATION_MODE !== "maintainer-reviewed-v1")
      return new Response(null, { status: 503, headers: { "Cache-Control": "no-store" } });
    const registry = env.REGISTRY.getByName("pilot");
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/directory")
      return directory(registry, url, env.REPRODUCTIONS);
    return registry.fetch(request);
  },
  async scheduled(_event, env) {
    await env.REGISTRY.getByName("pilot").cleanup();
  },
};
