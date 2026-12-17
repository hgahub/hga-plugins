"""Static workload hints. No fixture is executed."""
import copy
import subprocess
from pathlib import Path

import pytest

from conftest import load

ROOT = Path(__file__).resolve().parents[2]
LOCUST = b"class Reader(HttpUser):\n    @task\n    def read(self): self.client.get('/items')"
K6 = b"""import http from 'k6/http'; export const options = {vus: 8}; http.get('/items');"""


@pytest.fixture
def ranker(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return load("recognize_rank", str(ROOT / "scripts/recognize_rank.py"))


@pytest.mark.parametrize("data,reason", [
    (LOCUST, "locust-http-tasks"),
    (K6, "k6-http-schedule"),
    (b'<stringProp name="ThreadGroup.num_threads">10</stringProp><HTTPSamplerProxy/>', "jmeter-http-threads"),
    (b"threadGroup(2, httpSampler(url))", "jmeter-http-threads"),
    (b"scenarios:\n  - loop:\n    - get:\n        url: /items", "http-scenario-flow"),
    (b"locust --host http://example.invalid --clients 5", "locust-http-invocation"),
    (b"wrk -c 10 https://example.invalid", "http-load-command"),
    (b'import {browser} from "k6/browser"; a={executor:"x"}; b={executor:"x"}; page.goto(url)',
     "k6-parallel-scenarios"),
])
def test_request_and_driver(ranker, data, reason):
    assert ranker.signal(data) == reason


@pytest.mark.parametrize("data", [
    b"image: loadgenerator\nenv: USERS=10 RATE=1",
    b"def helper(self): self.client.get('/items')",
    b"class Reader(HttpUser):\n    @task\n    def test(self): self.client.grpc()",
    b'import {browser} from "k6/browser"; x={iterations:1, vus:1}; page.goto(url)',
    b"/** " + K6 + b" */", b"// " + K6, b"\x00" + K6, b"\xff" + K6,
    pytest.param(K6 + b" " * (256 * 1024), id="oversized-k6"),
    b"while true; do curl http://service/ready; done",
    b'<stringProp name="ThreadGroup.num_threads">1</stringProp><HTTPSamplerProxy/>',
])
def test_abstain(ranker, data):
    assert ranker.signal(data) is None


def test_scope_no_match_bound_and_order(ranker):
    from recognize_eval import library
    cards = library()
    files = {f"{i:02}.js": i for i in range(14)}
    case = dict(original=dict(status="failed", check_id=ranker.CHECK), files=files, baseline=["00.js"])
    before = copy.deepcopy(case)
    reads = []

    def read(i):
        reads.append(i)
        return K6 if i > 0 else b""

    for options in ({}, dict(platform="desktop", latency_target=True)):
        assert ranker.rank(case, cards, read, **options).card == "no-match"
    assert ranker.rank(case, [], read, latency_target=True).card == "no-match"
    for status in ("ok", "not_assessed"):
        other = dict(case, original=dict(case["original"], status=status))
        assert ranker.rank(other, cards, read, latency_target=True).card == "no-match"
    assert not reads
    result = ranker.rank(case, cards, read, latency_target=True)
    assert reads == list(range(12))
    assert result.paths == ("01.js", "02.js", "03.js")
    assert set(result.reasons) == set(result.paths)
    assert case == before
    empty = ranker.rank(case, cards, lambda _: b"", latency_target=True)
    assert empty == ranker.Ranking(("00.js",), "no-match", {})


def test_git_objects_only(ranker, tmp_path, monkeypatch):
    from recognize_eval import library
    monkeypatch.setattr(ranker.recognize, "active_library", lambda *_: {"patterns": library()})

    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init")
    source = tmp_path / "locustfile.py"
    source.write_bytes(LOCUST)
    git("add", "locustfile.py")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-m", "fixture")
    source.write_bytes(b"")
    (tmp_path / "k6.js").write_bytes(K6)
    assert ranker.local(tmp_path, False)["suggestions"] == []
    result = ranker.local(tmp_path, True)
    assert result["suggestions"] == [{"path": "locustfile.py", "reason": "locust-http-tasks"}]
    assert result["path_check"] == "failed"
    assert source.read_bytes() == b""
