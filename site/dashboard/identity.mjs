// This module can also run locally for enrollment. Never derive membership from email.
export async function principal(audience, provider, connection, user) {
  const tuple = JSON.stringify([audience, provider, connection, user]);
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(tuple));
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, "0")).join("");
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
