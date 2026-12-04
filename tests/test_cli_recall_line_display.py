"""`c3 recall` の表示の無害化。

- `c3 recall search`: hit の path / source_type / chunk_label（1 行の欄）は、hit を組み立てる
  `_filter_hits` で 1 行向けに無害化され、`--json` と人間向けの両方が同じ値を使う。
  snippet（複数行の欄）は LF を改行として残し、CR は生で出ない。
- `c3 recall stats` の人間向け出力: index_path・rebuilt_at・model（索引メタ由来の 1 行の欄）。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pytest

from c3 import cli_recall
from c3.recall_index import ChunkRecord

# LF 以外の制御・不可視文字（CR・タブ・C0・C1・ゼロ幅・行区切り・双方向制御・BOM）。
_BAD_CHARS_RE = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)

_EVIL = "x\r\nFAKE-ROW\x1b[31m\x9b31m\u202eevil\u200b\u2028tail"


def _record(**over) -> ChunkRecord:
    fields = {
        "source_type": "report",
        "path": "a/b.md",
        "chunk_id": "label",
        "snippet": "body",
        "mtime": 0.0,
    }
    fields.update(over)
    return ChunkRecord(**fields)


def _hits(**over) -> list[dict]:
    return cli_recall._filter_hits(
        [(1, 0.1, _record(**over))], source_filter="all", min_score=0.0, top=5
    )


def _assert_clean_line_value(value: str, what: str) -> None:
    bad = _BAD_CHARS_RE.findall(value) + re.findall("[\r\n]", value)
    assert not bad, f"{what} に生の制御・不可視文字が残っている: {[hex(ord(c)) for c in bad]}"


def test_json_line_fields_are_sanitized(capsys):
    """--json の path・source_type・chunk_label は 1 行向けで無害化される。"""
    hits = _hits(path="p" + _EVIL, source_type="s" + _EVIL, chunk_id="l" + _EVIL)
    cli_recall._print_search_json("q", hits)
    payload = json.loads(capsys.readouterr().out)
    (hit,) = payload["hits"]
    _assert_clean_line_value(hit["path"], "path")
    _assert_clean_line_value(hit["source_type"], "source_type")
    _assert_clean_line_value(hit["chunk_label"], "chunk_label")


def test_human_evil_fields_emit_no_raw_controls_and_no_fake_row(capsys, monkeypatch):
    """人間向け出力は、_filter_hits で組み立てた hit を表示して生の制御文字・偽の行が出ない。"""
    monkeypatch.setenv("NO_COLOR", "1")
    hits = _hits(path="p" + _EVIL, source_type="s" + _EVIL, chunk_id="l" + _EVIL)
    cli_recall._print_search_human("q", hits)
    out = capsys.readouterr().out
    bad = _BAD_CHARS_RE.findall(out) + re.findall("\r", out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in out.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"偽の行が現れている: {fake}"


def test_human_snippet_has_no_cr_but_keeps_line_breaks(capsys, monkeypatch):
    """snippet は複数行の欄: CR は生で出ず、LF は改行として残る。"""
    monkeypatch.setenv("NO_COLOR", "1")
    hits = _hits(snippet="first\r\nsecond\rthird\x1b[31m\x9b")
    cli_recall._print_search_human("q", hits)
    out = capsys.readouterr().out
    assert "\r" not in out, f"CR が生で出ている: {out!r}"
    assert not _BAD_CHARS_RE.findall(out), f"制御・不可視文字が出ている: {out!r}"
    assert "first\n    second" in out, f"LF が改行として残っていない: {out!r}"


def _write_meta(repo: Path, **over) -> None:
    payload = {
        "model": "m",
        "dim": 4,
        "created_at": "2026-01-01T00:00:00",
        "rebuilt_at": "2026-01-02T00:00:00",
        "chunks": {},
    }
    payload.update(over)
    meta = repo / ".claude" / "state" / "recall_meta.json"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps(payload), encoding="utf-8")


def test_stats_human_line_fields_are_sanitized(tmp_path, capsys, monkeypatch):
    """recall stats の人間向け出力: rebuilt_at・model に生の制御・不可視文字・偽の行が出ない。"""
    monkeypatch.setenv("NO_COLOR", "1")
    repo = tmp_path / "repo"
    (repo / ".claude").mkdir(parents=True)
    _write_meta(repo, model="m" + _EVIL, rebuilt_at="t" + _EVIL)
    rc = cli_recall.handle(
        argparse.Namespace(recall_command="stats", json=False, target=repo)
    )
    assert rc == 0
    out = capsys.readouterr().out
    bad = _BAD_CHARS_RE.findall(out) + re.findall("\r", out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in out.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"偽の行が現れている: {fake}"


def test_stats_human_index_path_is_sanitized(capsys, monkeypatch):
    """recall stats の人間向け出力: index_path に生の制御・不可視文字・偽の行が出ない。

    index_path は実ファイルシステムの名前に由来し、Windows ではタブ・ESC を含む名前の
    ディレクトリを作れないため、統計の値を直接与えて表示を測る。
    """
    monkeypatch.setenv("NO_COLOR", "1")
    stats = {
        "total_chunks": 0,
        "by_source": {},
        "model": "m",
        "dim": 4,
        "created_at": None,
        "rebuilt_at": "t",
        "index_path": "/idx" + _EVIL,
        "index_size_bytes": 0,
    }
    cli_recall._print_stats_human(stats)
    out = capsys.readouterr().out
    bad = _BAD_CHARS_RE.findall(out) + re.findall("\r", out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in out.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"偽の行が現れている: {fake}"


def test_control_normal_hit_prints_fields(capsys, monkeypatch):
    """対照: 通常の値はそのまま出る（日本語の path を含む）。"""
    monkeypatch.setenv("NO_COLOR", "1")
    cli_recall._print_search_human("q", _hits(path="日本語/b.md"))
    out = capsys.readouterr().out
    assert "日本語/b.md" in out and "report" in out and "label" in out


def test_control_normal_json_values_unchanged(capsys):
    """対照: 通常の値は --json でもそのまま出る。"""
    cli_recall._print_search_json("q", _hits(path="日本語/b.md"))
    (hit,) = json.loads(capsys.readouterr().out)["hits"]
    assert (hit["path"], hit["source_type"], hit["chunk_label"]) == ("日本語/b.md", "report", "label")


@pytest.mark.parametrize("field", ["rebuilt_at", "model"])
def test_control_stats_normal_values_unchanged(tmp_path, capsys, monkeypatch, field):
    """対照: 通常の rebuilt_at・model は stats の人間向け出力でそのまま出る。"""
    monkeypatch.setenv("NO_COLOR", "1")
    repo = tmp_path / "repo"
    (repo / ".claude").mkdir(parents=True)
    _write_meta(repo, **{field: "normal-value-1"})
    cli_recall.handle(argparse.Namespace(recall_command="stats", json=False, target=repo))
    assert "normal-value-1" in capsys.readouterr().out
