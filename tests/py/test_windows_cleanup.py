"""Cross-platform failure injection and native Windows process-tree checks for #219."""
import os
import subprocess
import sys
from unittest.mock import Mock, call

import pytest

from conftest import load

review = load("cleanup_review", "app-review/scripts/review.py")
win = load("cleanup_windows_job", "app-review/scripts/windows_job.py")


@pytest.fixture
def launch(monkeypatch):
    proc = Mock(pid=731, returncode=None)
    proc.poll.return_value = None
    monkeypatch.setattr(review, "windows_job", win)
    monkeypatch.setattr(win, "start", Mock(return_value=proc))
    monkeypatch.setattr(win, "assign", Mock(return_value=None))
    monkeypatch.setattr(win, "close", Mock())
    monkeypatch.setattr(win, "_taskkill", Mock())
    monkeypatch.setattr(win, "_terminate", Mock(return_value=True))
    monkeypatch.setattr(review, "list_commands", lambda repo: [])
    return proc


@pytest.mark.parametrize("failure", [
    PermissionError(), FileNotFoundError(), subprocess.CalledProcessError(1, "taskkill"),
    subprocess.TimeoutExpired("taskkill", 3), None,
])
def test_unverified_fallback_warns_and_masks_output(launch, tmp_path, failure, capsys):
    token = "ghp_" + "Zq7Lm2Xc9Vb4Nn8Kp3Rt6Wy1Ua5Se0Df7Gh2J"
    win._taskkill.side_effect = failure
    launch.communicate.side_effect = [subprocess.TimeoutExpired("test", 1), (token.encode(), None)]
    ev = review.run_command(tmp_path, ["test"], 1, other=True)
    assert ev["exit_code"] == 124 and "timed out" in ev["output"]
    assert "may still be running" in ev["output"] and "stopped" not in ev["output"]
    assert token not in ev["output"]
    assert capsys.readouterr().err.strip() == review._CLEANUP_WARNING
    win._taskkill.assert_called_once_with(launch.pid)
    launch.kill.assert_called_once()
    assert launch.communicate.call_args_list == [call(input=b"1", timeout=1), call(timeout=3)]


def test_exited_parent_without_job_never_targeted_by_pid(launch):
    launch.poll.return_value = 0
    launch.communicate.side_effect = subprocess.TimeoutExpired("test", 1)
    raw, code, note = review._collect(launch, 1)
    assert raw == b"" and code == 124 and "may still be running" in note
    win._taskkill.assert_not_called()
    launch.kill.assert_not_called()


@pytest.mark.parametrize("verified,drained", [(True, True), (True, False), (False, True)])
def test_job_and_output_must_both_finish(launch, verified, drained):
    job = object()
    win.assign.return_value = job
    win._terminate.return_value = verified
    timeout = subprocess.TimeoutExpired("test", 1)
    launch.communicate.side_effect = [timeout, (b"output", None) if drained else timeout]
    _, code, note = review._collect(launch, 1)
    assert code == 124
    assert ("Process group stopped" in note) == (verified and drained)
    assert ("may still be running" in note) == (not verified or not drained)
    win._terminate.assert_called_once_with(job)
    win.close.assert_called_once_with(job)
    assert win._taskkill.called == (not verified)


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt(), SystemExit(143)])
def test_interruption_preserved_and_unconfirmed_cleanup_reported(launch, interrupt, capsys):
    win.assign.return_value = object()
    win._terminate.return_value = False
    win._taskkill.side_effect = PermissionError()
    launch.kill.side_effect = PermissionError()
    launch.communicate.side_effect = interrupt
    with pytest.raises(type(interrupt)) as caught:
        review._collect(launch, 20)
    assert caught.value is interrupt
    assert "may still be running" in capsys.readouterr().err
    win.close.assert_called_once_with(win.assign.return_value)


@pytest.mark.skipif(os.name != "nt", reason="Windows job and inherited pipe")
def test_windows_job_stops_descendant_after_launcher_exit(tmp_path):
    # The child holds stdout open after both its parent and the launcher exit.
    marker = tmp_path / "child finished"
    ready = tmp_path / "child started"
    child = tmp_path / "worker.py"
    child.write_text(f"import time\nopen({str(ready)!r},'w').close()\ntime.sleep(5)\n"
                     f"open({str(marker)!r},'w').close()\n", encoding="utf-8")
    parent = tmp_path / "parent.py"
    parent.write_text(f"import subprocess, sys\nsubprocess.Popen([sys.executable, {str(child)!r}], stdout=sys.stdout)\n",
                      encoding="utf-8")
    proc = win.start(subprocess.list2cmdline([sys.executable, str(parent)]), tmp_path)
    job = win.assign(proc)
    try:
        assert job is not None, "A private job is required for this native test"
        with pytest.raises(subprocess.TimeoutExpired):
            proc.communicate(input=b"1", timeout=3)
        assert ready.exists() and proc.poll() == 0
        assert win.stop(proc, job)
        proc.communicate(timeout=3)
        assert not marker.exists()
    finally:
        if proc.poll() is None:
            proc.kill()
        win.close(job)
