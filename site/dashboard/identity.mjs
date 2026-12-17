async function digest(fields) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(fields)));
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, "0")).join("");
}

// This module can also run locally for enrollment. Never derive membership from email.
export function principal(audience, provider, connection, user) {
  return digest([audience, provider, connection, user]);
}

// Detect stale tabs without putting the invitation key or login time in the page.
// This marker never authenticates a request or selects a database row.
export function logoutMarker(actor) {
  return digest(["hga/logout/v1", actor.key, actor.iat]);
}

// Keep a stale tab from importing into a different session or invitation.
export function syncMarker(actor, row) {
  return digest(["hga/sync/v1", actor.key, actor.iat, row.tenant, row.valid_from, row.expires]);
}

export async function authenticate(access, env) {
  if (!access || !env.ACCESS_AUD || access.aud !== env.ACCESS_AUD) return null;
  const identity = await access.getIdentity();
  if (!identity || identity.service_token_status || identity.service_token_id || identity.is_warp) return null;
  const { idp, user_uuid: user, iat } = identity;
  const provider = idp?.type;
  if (provider !== "github" && provider !== "google") return null;
  const connection = provider === "github" ? env.GITHUB_IDP : env.GOOGLE_IDP;
  if (!connection || connection !== idp.id || env.GITHUB_IDP === env.GOOGLE_IDP) return null;
  if (typeof user !== "string" || !user.trim() || !Number.isSafeInteger(iat)) return null;
  return { key: await principal(access.aud, provider, connection, user), provider, iat };
}
