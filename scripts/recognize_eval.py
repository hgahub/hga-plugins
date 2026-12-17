"""Offline, fixed-cohort evaluation of Recognize pilot 1."""
import hashlib
import json
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

import recognize
from recognize_cohort import CHECK, PILOT, WORKLOAD

DAY = date(2026, 12, 17)
BASELINE = "3eaaccad2d61293b721492db0898dc567d5c52890a911411e994b312fd57dd7a"
CARDS = "f0f8f060502cb243c2c9ea07ca9d22b706c153db0518d999736658b7f929edfd"


def pinned(path, digest):
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != digest:
        raise ValueError("Frozen pilot input changed")
    return text


def library():
    return recognize.active_library(pinned(recognize.LIBRARY, CARDS), DAY)["patterns"]


class Leads(NamedTuple):
    paths: tuple
    card: str = "no-match"


def suggest(case, cards, *, platform="web-service", latency_target=True):
    """Rank paths only. No labels or project contents are available to the matcher."""
    baseline = Leads(tuple(case["baseline"]))
    original = case["original"]
    if not latency_target or original["check_id"] != CHECK or original["status"] != "failed":
        return baseline
    for card in cards:
        scope = card["applicability"]
        if (card["id"] != "latency-benchmark" or scope["platform"] != platform
                or scope["check_id"] != CHECK or scope["build_system"] != "independent"):
            continue
        extra = [path for path in sorted(case["files"]) if WORKLOAD.search(path)]
        paths = tuple(dict.fromkeys(extra + list(baseline.paths)))[:3]
        if paths != baseline.paths:
            return Leads(paths, card["id"])
    return baseline


class Score(NamedTuple):
    returned: int
    useful: int
    misses: int
    families: frozenset

    @property
    def false_leads(self):
        return self.returned - self.useful


def proceed(total, positives, unmatched, a, b, delta_ms):
    return (total == 12 and 4 <= positives <= total - 3 and unmatched > 0
            and a.returned > 0 and b.returned > 0
            and Fraction(b.useful, b.returned) - Fraction(a.useful, a.returned) >= Fraction(1, 10)
            and a.families <= b.families and len(b.families - a.families) >= 2
            and b.misses <= a.misses and b.false_leads <= a.false_leads and delta_ms <= 1)
