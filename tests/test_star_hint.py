"""The star hint is for people: once per computer, never for automation."""

import sys

import pytest

import dwm_cli


@pytest.fixture
def home(monkeypatch, tmp_path):
    for name in dwm_cli._AUTOMATION_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return tmp_path


def _use_terminal(monkeypatch, redirected=None):
    # Called from the test body because pytest replaces the streams after setup.
    for name in ("stdin", "stdout", "stderr"):
        tty = name != redirected
        monkeypatch.setattr(getattr(sys, name), "isatty", lambda tty=tty: tty, raising=False)


def _compile(tmp_path, capsys, monkeypatch, redirected=None):
    _use_terminal(monkeypatch, redirected)
    assert dwm_cli.main(["expr", "Y = A & B", "-o", str(tmp_path / "y.dwm")]) == 0
    out, err = capsys.readouterr()
    assert dwm_cli.REPO_URL not in out
    return dwm_cli.REPO_URL in err


def test_shown_once(home, capsys, monkeypatch):
    assert _compile(home, capsys, monkeypatch)
    assert not _compile(home, capsys, monkeypatch)


def test_not_shown_without_a_file(home, capsys, monkeypatch):
    _use_terminal(monkeypatch)
    assert dwm_cli.main(["expr", "Y = A & B"]) == 0
    assert dwm_cli.REPO_URL not in capsys.readouterr().err
    assert not dwm_cli._hint_marker().exists()


@pytest.mark.parametrize("name", dwm_cli._AUTOMATION_VARS)
def test_not_shown_to_automation(home, capsys, monkeypatch, name):
    monkeypatch.setenv(name, "1")
    assert not _compile(home, capsys, monkeypatch)
    assert not dwm_cli._hint_marker().exists()


@pytest.mark.parametrize("stream", ["stdin", "stdout", "stderr"])
def test_not_shown_when_redirected(home, capsys, monkeypatch, stream):
    assert not _compile(home, capsys, monkeypatch, redirected=stream)
    assert not dwm_cli._hint_marker().exists()


def test_not_shown_when_it_cannot_be_remembered(home, capsys, monkeypatch):
    (home / "state").write_text("a file where the folder should be")
    assert not _compile(home, capsys, monkeypatch)
