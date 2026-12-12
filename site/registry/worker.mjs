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
    return env.REGISTRY.getByName("pilot").fetch(request);
  },
  async scheduled(_event, env) {
    await env.REGISTRY.getByName("pilot").cleanup();
  },
};
