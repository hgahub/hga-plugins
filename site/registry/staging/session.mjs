import { randomBytes, createHash } from "node:crypto";

const key = () => randomBytes(32).toString("hex");
const digest = (value) => createHash("sha256").update(value).digest("hex");

export function session(lifetime = 600000, proofLifetime = 90000) {
  const stage = key(),
    alice = key(),
    bob = key(),
    moderator = key();
  const start = Date.now() - 1000;
  const end = start + lifetime;
  const proof = {
    id: "p1",
    app: "demo.app",
    publisher: "alice",
    name: "Pocket Notes",
    version: "1",
    platform: 1,
    build: "109",
    artifactSha256: "a".repeat(64),
    verifiedAt: start,
    expiresAt: end,
  };
  const second = {
    ...proof,
    id: "p2",
    version: "2",
    build: "220",
    artifactSha256: "b".repeat(64),
    expiresAt: start + proofLifetime,
  };
  const independent = {
    ...proof,
    id: "p3",
    app: "demo.timer",
    publisher: "bob",
    name: "Kitchen Timer",
    artifactSha256: "c".repeat(64),
  };
  const trust = {
    credentials: { alice: digest(alice), bob: digest(bob), moderator: digest(moderator) },
    proofs: [proof, second, independent],
  };
  return { stage, alice, bob, moderator, config: { start, end, digest: digest(stage), trust } };
}
