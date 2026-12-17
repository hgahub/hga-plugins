"""List the current, locally curated D.A.R.T. testing hypotheses. No project input."""
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "docs" / "recognize.json"

# Repository review is the trust boundary. Pin the entire record, including
# the source, prose and lifecycle. Never accept approvals from the data file.
REVIEWED = {
    "partial-handoff": "7cd3bb7ddec04689da7f16f63b81fc2ad65b86eb95a3423775751ad6e832df72",
    "multiline-masking": "4d1edd18339349cfd19e5d29277d2d6e4e388287bc416a51e5edc88713ee2426",
    "latency-benchmark": "4b45242c256872766127c9b032fb05bf465d7cd24305c075e81a1abee0d58301",
}


def fingerprint(pattern):
    encoded = json.dumps(pattern, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def _day(value):
    if not isinstance(value, str):
        raise ValueError("Invalid date")
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD")
    return day


def _active(pattern, today):
    start = _day(pattern["valid_from"])
    end = _day(pattern["expires_on"])
    if end <= start:
        raise ValueError("Invalid review interval")
    withdrawal = pattern["withdrawn_on"]
    if withdrawal is not None:
        end = min(end, _day(withdrawal))
    return start <= today < end


def active_library(raw, today):
    """Validate the entire snapshot before returning any active records."""
    data = json.loads(raw, object_pairs_hook=_unique)
    if (not isinstance(data, dict) or set(data) != {"schema", "patterns"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or not isinstance(data["patterns"], list)):
        raise ValueError("Invalid Recognize library")
    by_id = {}
    for pattern in data["patterns"]:
        key = pattern.get("id") if isinstance(pattern, dict) else None
        if (not isinstance(key, str) or key in by_id or key not in REVIEWED
                or fingerprint(pattern) != REVIEWED[key]):
            raise ValueError("Unreviewed or duplicate pattern")
        by_id[key] = pattern
    if by_id.keys() != REVIEWED.keys():
        raise ValueError("Incomplete library")
    return {"schema": 1, "patterns": [by_id[k] for k in sorted(by_id) if _active(by_id[k], today)]}


def main():
    try:
        snapshot = active_library(LIBRARY.read_text(encoding="utf-8"), datetime.now(timezone.utc).date())
    except (OSError, ValueError, RecursionError):
        print("Recognize library unavailable or unreviewed.", file=sys.stderr)
        return 1
    print(json.dumps(snapshot, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
