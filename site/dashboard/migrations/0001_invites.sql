-- One private workspace per invitation. No email, tokens or metrics.
CREATE TABLE invites (
  principal TEXT PRIMARY KEY NOT NULL CHECK (length(principal) = 64),
  tenant TEXT UNIQUE NOT NULL CHECK (length(tenant) BETWEEN 1 AND 32 AND tenant NOT GLOB '*[^a-z0-9-]*'),
  valid_from INTEGER NOT NULL,
  expires INTEGER NOT NULL CHECK (expires > valid_from AND expires <= valid_from + 86400),
  signed_out INTEGER NOT NULL DEFAULT 0
) STRICT;
