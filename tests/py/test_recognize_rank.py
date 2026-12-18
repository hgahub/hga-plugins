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
    assert ranker._possible_workload(data.lower())


@pytest.mark.parametrize("header", [
    b'headers = {"Accept": "*/*"}',
    b"headers = {'Accept': 'text/*'}",
    br'headers = {"Example": "a \"quoted\" <!-- marker"}',
])
def test_quoted_comment_markers_preserve_http_tasks(ranker, header):
    source = LOCUST.replace(b"@task", header + b"\n    @task")
    assert ranker.signal(source) == "locust-http-tasks"


def test_quoted_marker_does_not_expose_commented_workloads(ranker):
    prefix = b'const accept = "*/*";\n'
    assert ranker.signal(b'const accept = `*/*`;\n' + K6) == "k6-http-schedule"
    assert ranker.signal(prefix + b"/* " + K6 + b" */") is None
    assert ranker.signal(prefix + b"<!-- " + K6 + b" -->") is None
    assert ranker.signal(prefix + b"/* " + K6) is None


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
    assert ranker.local(tmp_path, True, filtered=True) == result
    assert source.read_bytes() == b""


def test_non_utf8_git_paths(ranker, tmp_path, monkeypatch):
    from recognize_eval import library
    monkeypatch.setattr(ranker.recognize, "active_library", lambda *_: {"patterns": library()})

    # Create raw tree entries without asking the host filesystem to store their names.
    def git(*args, data=b""):
        return subprocess.check_output(
            ["git", "-C", str(tmp_path), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             *args], input=data,
        ).strip().decode("ascii")

    git("init", "--quiet")
    oid = git("hash-object", "-w", "--stdin", data=LOCUST)
    names = [b"locustfile.py", b"locust-\xff.py", b"locust-\xfe.py", b"notes-\xff.txt"]
    tree = git("mktree", "-z", data=b"".join(
        b"100644 blob " + oid.encode("ascii") + b"\t" + name + b"\0" for name in names))
    git("update-ref", "HEAD", git("commit-tree", tree, "-m", "fixture"))
    result = ranker.local(tmp_path, True)
    assert result["candidates"] == 3
    assert {item["path"].encode("utf-8", "surrogateescape") for item in result["suggestions"]} == set(names[:3])


def test_filter_keeps_supported_baseline_without_filling_slots(ranker):
    from recognize_eval import library
    files = {"load-test.js": 1, "performance.js": 2, "locustfile.py": 3, "helper.js": 2}
    case = dict(original=dict(status="failed", check_id=ranker.CHECK),
                files=files, baseline=["performance.js", "load-test.js"])
    before = copy.deepcopy(case)
    reads = []

    def read(oid):
        reads.append(oid)
        return {1: K6, 2: b"// report k6 metrics", 3: LOCUST}[oid]

    cards = library()
    for opts in (dict(latency_target=False), dict(latency_target=True, platform="desktop")):
        assert not ranker.rank(case, cards, read, filtered=True, **opts).paths
    assert not ranker.rank(case, [], read, filtered=True, latency_target=True).paths
    assert reads == []
    result = ranker.rank(case, cards, read, filtered=True, latency_target=True)
    assert result.paths == ("load-test.js", "locustfile.py")
    assert result.card == "latency-benchmark" and set(result.reasons) == set(result.paths)
    assert sorted(reads) == [1, 2, 3]
    assert case == before
    reads.clear()
    case["original"]["status"] = "ok"
    kept = ranker.rank(case, cards, read, filtered=True, latency_target=True)
    assert kept == ranker.Ranking(("load-test.js",), "no-match", {"load-test.js": "k6-http-schedule"})
    assert sorted(reads) == [1, 2]
    case["original"]["status"] = "not_assessed"
    assert not ranker.rank(case, cards, read, filtered=True, latency_target=True).paths


def test_filter_abstains_on_filename_and_bounds_reads(ranker):
    from recognize_eval import library
    case = dict(original=dict(status="failed", check_id=ranker.CHECK),
                files={f"performance-{i:02}.go": i for i in range(13)}, baseline=["performance-00.go"])
    reads = []

    def read(i):
        reads.append(i)
        return b"func BenchmarkEncode(b *testing.B) {}" if i < 12 else K6

    assert not ranker.rank(case, library(), read, filtered=True, latency_target=True).paths
    assert reads == list(range(12))
    assert ranker.rank(case, library(), read, latency_target=True).paths == tuple(case["baseline"])


def test_go_launch_requires_matching_local_driver(ranker):
    from recognize_eval import library
    path = "bench/run.yaml"
    files = {path: 1, "bench/main.go": 2, "other/main.go": 3}
    case = dict(original=dict(status="ok", check_id=ranker.CHECK), files=files, baseline=[path])
    manifest = b'image: ko://example.org/app/bench\nargs: ["-target=shop", "--duration=2m"]'
    source = b'"shop": {Method: http.MethodGet}\nrate := vegeta.Rate{Freq: 3}\na.Attack(t, rate, d, "test")'
    assert ranker._inspection_pool(files, [path], False) == {path: 1, "bench/main.go": 2}

    def run(yaml, go):
        return ranker.rank(case, library(), {1: yaml, 2: go}.__getitem__, filtered=True, latency_target=True)

    assert run(manifest, source).reasons == {path: "go-http-load-invocation"}
    assert not run(manifest.replace(b"shop", b"unrelated"), source).paths
    assert not run(manifest.replace(b"2m", b"0m"), source).paths
    assert not run(manifest, b"/*" + source + b"*/").paths
    assert not run(manifest, source.replace(b'"shop":', b'other: true, // "shop":\n"else":')).paths
    assert not run(manifest, source.replace(b"http.MethodGet", b"other")).paths
    case["original"]["status"] = "failed"
    del files["other/main.go"]
    assert run(manifest, source).paths == ("bench/main.go", path)
    with_url = source.replace(b'"shop":', b'"shop" :').replace(
        b'http.MethodGet}', b'http.MethodGet, URL: "https://example.test/shop"}')
    assert run(manifest, with_url).paths == ("bench/main.go", path)


@pytest.mark.parametrize("source", [
    b"package main\nvar x = 1 // http.MethodGet vegeta.Rate{ a.Attack(",
    b'labels := map[string]int{"http.MethodGet": 1}\nrate := vegeta.Rate{Freq: 3}\na.Attack(t, rate, d, name)',
    b"method := http.MethodGet\nrate := vegeta.Rate{Freq: 3} // a.Attack(t, rate, d, name)",
    b'const doc = "http.MethodGet vegeta.Rate{Freq: 1} a.Attack(t, rate, d, name)"',
    b"const doc = `http.MethodGet\nvegeta.Rate{Freq: 1}\na.Attack(t, rate, d, name)`",
])
def test_go_driver_requires_executable_signals(ranker, source):
    from recognize_eval import library
    case = dict(original=dict(status="failed", check_id=ranker.CHECK),
                files={"bench/main.go": 1}, baseline=[])
    result = ranker.rank(case, library(), lambda _: source, latency_target=True, filtered=True)
    assert not result.paths


def test_standalone_go_driver_needs_no_named_targets(ranker):
    from recognize_eval import library
    case = dict(original=dict(status="failed", check_id=ranker.CHECK),
                files={"load.go": 1}, baseline=[])
    raw = b'method := http.MethodGet\nrate := vegeta.Rate{Freq: 5}\na.Attack(t, rate, d, "demo")'
    result = ranker.rank(case, library(), lambda _: raw, latency_target=True, filtered=True)
    assert result.reasons == {"load.go": "vegeta-http-rate"}


def test_git_batch_binary_framing_and_deduplication(ranker):
    calls = []

    def git(*args, data):
        calls.append((args, data))
        return b"a blob 3\nx\n\0\nb blob 0\n\n"

    read = ranker._batch_reader(git, {"one": "a", "two": "b", "alias": "a"})
    assert not calls
    assert read("b") == b"" and read("a") == b"x\n\0"
    assert calls == [(("cat-file", "--batch"), b"a\nb\n")]


@pytest.mark.parametrize("output", [
    b"a missing\n", b"a tree 0\n\n", b"x blob 0\n\n", b"a blob 4\nx\n", b"a blob 262145\n",
])
def test_bad_git_batch_fails_closed(ranker, output):
    read = ranker._batch_reader(lambda *args, **kwargs: output, {"file": "a"})
    with pytest.raises(ValueError):
        read("a")
