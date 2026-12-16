import { DurableObject } from "cloudflare:workers";
import { directory } from "../directory.mjs";
import { handle } from "../registry.mjs";

function denied(status = 403) {
  return new Response(null, { status, headers: { "Cache-Control": "no-store" } });
}

export class StagingRegistry extends DurableObject {
  async fetch(request) {
    const { end, trust } = JSON.parse(this.env.STAGE_SESSION);
    if (Date.now() >= end) return denied();
    if ((await this.ctx.storage.getAlarm()) === null) await this.ctx.storage.setAlarm(end);
    return handle(request, this.ctx.storage, {
      PUBLICATION_MODE: "maintainer-reviewed-v1",
      PUBLICATION_INTAKE: "approved-v1",
      PUBLICATION_TRUST: JSON.stringify(trust),
    });
  }

  async storageStatus() {
    // Read without invoking fetch(), sweeping records or setting an alarm.
    const alarm = await this.ctx.storage.getAlarm();
    return { populated: Array.from(this.ctx.storage.kv.list({ limit: 1 })).length > 0, alarm };
  }

  async alarm() {
    await this.ctx.storage.deleteAll();
  }
}

export default {
  async fetch(request, env) {
    try {
      const session = JSON.parse(env.STAGE_SESSION);
      const key = request.headers.get("X-HGA-Stage") ?? "";
      const now = Date.now();
      if (
        !/^[a-f0-9]{64}$/.test(key) ||
        !Number.isSafeInteger(session.start) ||
        !Number.isSafeInteger(session.end) ||
        now < session.start ||
        now >= session.end ||
        session.end - session.start > 86400000
      )
        return denied();
      const bytes = new TextEncoder();
      const hash = await crypto.subtle.digest("SHA-256", bytes.encode(key));
      const hex = Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
      if (!crypto.subtle.timingSafeEqual(bytes.encode(hex), bytes.encode(session.digest))) return denied();
      const url = new URL(request.url);
      if (url.search) return denied(400);
      // A probe key cannot read or write reports. Only the operator's secret
      // selects the two objects. The request never supplies an object name.
      if ("inspect" in session) {
        if (url.pathname !== "/storage-status" || request.method !== "GET") return denied();
        const results = await Promise.all(
          session.inspect.map((id) => env.STAGE.getByName(id).storageStatus()),
        );
        return Response.json(results, { headers: { "Cache-Control": "no-store" } });
      }
      // A fresh session always selects an empty object, including during recovery.
      const registry = env.STAGE.getByName(session.digest);
      if (url.pathname === "/directory") {
        if (request.method === "POST") {
          const filters = request.headers.get("X-HGA-Filters") ?? "";
          if (filters.length > 1024) return denied(400);
          url.search = filters;
        } else if (request.method !== "GET") return denied(405);
        return directory(registry, url);
      }
      const clean = new Request(request);
      clean.headers.delete("X-HGA-Stage");
      clean.headers.delete("X-HGA-Filters");
      return registry.fetch(clean);
    } catch {
      return denied();
    }
  },
};
