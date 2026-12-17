"""List the current, locally curated D.A.R.T. testing hypotheses. No project input."""
import hashlib
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "docs" / "recognize.json"
PUBLIC_REPO = re.escape("https://github.com/hgahub/hga-plugins/")
REVIEW_LINK = re.compile(PUBLIC_REPO + r"pull/[1-9][0-9]*(?:#discussion_r[0-9]+)?")
EVIDENCE_LINK = re.compile(PUBLIC_REPO + r"blob/[a-f0-9]{40}/(?:[\w-][\w.-]*/)*[\w-][\w.-]*#L[0-9]+-L[0-9]+")
PROSE = {"hypothesis", "counterexample", "safe_test", "expected_evidence", "limit"}
SCOPE = {"check_id", "platform", "build_system", "condition"}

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


def _validate_record(pattern):
    """A new pin does not waive the schema requirements for a revision."""
    if set(pattern) != PROSE | {
        "id", "version", "applicability", "source", "valid_from", "expires_on", "withdrawn_on"
    }:
        raise ValueError("Invalid pattern fields")
    if (not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", pattern["id"])
            or type(pattern["version"]) is not int or pattern["version"] < 1):
        raise ValueError("Invalid pattern identity")
    scope = pattern["applicability"]
    if not isinstance(scope, dict) or set(scope) != SCOPE:
        raise ValueError("Invalid applicability")
    for fields, keys in ((scope, SCOPE), (pattern, PROSE)):
        if any(not isinstance(fields[k], str) or not fields[k].strip() for k in keys):
            raise ValueError("Missing pattern text")

    source = pattern["source"]
    if not isinstance(source, dict) or set(source) not in ({"review", "evidence"}, {"review", "evidence", "cases"}):
        raise ValueError("Invalid source fields")
    if (not isinstance(source["review"], str) or not isinstance(source["evidence"], str)
            or not REVIEW_LINK.fullmatch(source["review"])
            or not EVIDENCE_LINK.fullmatch(source["evidence"])):
        raise ValueError("Expected public review and pinned evidence")
    if "cases" in source:
        cases = source["cases"]
        if not isinstance(cases, list) or not cases or any(not isinstance(c, str) or not c.strip() for c in cases):
            raise ValueError("Invalid calibration cases")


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
    return _validated_library(raw, today, REVIEWED)


def _validated_library(raw, today, reviewed):
    """Use only approvals supplied by trusted code, never by the card file."""
    data = json.loads(raw, object_pairs_hook=_unique)
    if (not isinstance(data, dict) or set(data) != {"schema", "patterns"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or not isinstance(data["patterns"], list)):
        raise ValueError("Invalid Recognize library")
    by_id = {}
    for pattern in data["patterns"]:
        key = pattern.get("id") if isinstance(pattern, dict) else None
        if (not isinstance(key, str) or key in by_id or key not in reviewed
                or fingerprint(pattern) != reviewed[key]):
            raise ValueError("Unreviewed or duplicate pattern")
        _validate_record(pattern)
        by_id[key] = pattern
    if by_id.keys() != reviewed.keys():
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
