-- One optional snapshot per invitation. Deleting the invitation removes it.
ALTER TABLE invites ADD COLUMN snapshot TEXT CHECK (length(snapshot) <= 512);
-- Advance on deletion too, so another tab cannot silently restore deleted data.
ALTER TABLE invites ADD COLUMN revision INTEGER NOT NULL DEFAULT 0;
