"""Separate, opt-in observation of an owner-operated test instance. Never loaded by static review."""
import argparse
import hashlib
import http.client
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review  # noqa: E402


TTL_SECONDS = 3600
ENDPOINT = "/health"


def scope(repo, report, port):
    """Match the strict report to the tracked checkout before accepting any observation."""
    snapshot = review.snapshot(repo)
    if (snapshot != report.get("checkout_sha256")
            or report["repository"] != review.mask(review.repo_name(repo))
            or report["commit"] != review.git(repo, "rev-parse", "HEAD").strip()):
        raise review.UsageError("need a strict report for the current checkout")
    digest = hashlib.sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema": 1, "report_sha256": digest, "checkout_sha256": snapshot, "port": port,
            "target": "127.0.0.1", "method": "GET", "path": ENDPOINT, "data": "synthetic",
            "owner_consent": True}


def observe(port):
    # No URL parsing, proxies, redirects, cookies, credentials, response body or app startup.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", ENDPOINT, headers={"Connection": "close"})
        with conn.getresponse() as response:
            return response.status
    except (OSError, http.client.HTTPException):
        raise review.UsageError("health check unavailable, no observation") from None
    finally:
        conn.close()


def observation(expected, code, observed_at):
    if type(code) is not int or not 100 <= code <= 599:
        raise review.UsageError("invalid HTTP status")
    if type(observed_at) is not int or not 0 <= time.time() - observed_at < TTL_SECONDS:
        raise review.UsageError("expired or invalid observation, not assessed")
    return dict(expected, observed_at=observed_at, http_status=code, status="ok" if code == 200 else "failed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", help="strict local JSON report")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--port", required=True, type=int, help="isolated loopback test port (1024–65535)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--read", metavar="FILE", help="check a saved observation offline, never refresh it")
    mode.add_argument("--owner-consent", action="store_true", help="owner approved this specific probe")
    parser.add_argument("--test-data", action="store_true", help="isolated instance with synthetic data only")
    args = parser.parse_args(argv)
    if args.owner_consent != args.test_data:
        parser.error("--owner-consent and --test-data are required together for a live check")
    if not 1024 <= args.port <= 65535:
        parser.error("use an unprivileged test port")
    try:
        repo = review.repo_root(args.repo)
        report = review.engine.load_report(args.report)
        expected = scope(repo, report, args.port)
        if args.read is not None:
            saved = review.engine.load_json(args.read)
            if not isinstance(saved, dict):
                raise review.UsageError("invalid observation")
            result = observation(expected, saved.get("http_status"), saved.get("observed_at"))
            # Compare JSON types too (true == 1 in Python). Never echo unapproved fields.
            if json.dumps(saved, sort_keys=True) != json.dumps(result, sort_keys=True):
                raise review.UsageError("invalid observation or different scope")
        else:
            code = observe(args.port)
            observed_at = int(time.time())
            scope(repo, report, args.port)  # discard observations if tracked state changed mid-request
            result = observation(expected, code, observed_at)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == "ok" else 1
    except (review.UsageError, review.engine.UsageError, review.engine.InvalidReport) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
