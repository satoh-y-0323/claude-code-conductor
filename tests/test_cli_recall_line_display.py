"""`c3 recall search` 人間向け出力の 1 行表示（path / source_type / chunk_label）。"""

from __future__ import annotations

import re

from c3 import cli_recall

_BAD_CHARS_RE = re.compile(
    "[\x00-\x08\x0b-\x1f\x7f-\x9f​-‏  ‪-‮⁦-⁩﻿\r]"
)


def _hit(**over) -> dict:
    hit = {
        "chunk_id": 1, "score": 0.9, "distance": 0.1,
        "source_type": "report",
        "path": "a/b.md",
        "chunk_label": "label",
        "snippet": "body",
    }
    hit.update(over)
    return hit


def test_evil_fields_emit_no_raw_controls_and_no_fake_row(capsys, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    evil = "x\r\nFAKE-ROW\x1b[31m\x9b31m‮evil​"
    hit = _hit(path="p" + evil, source_type="s" + evil, chunk_label="l" + evil)
    cli_recall._print_search_human("q", [hit])
    out = capsys.readouterr().out
    bad = _BAD_CHARS_RE.findall(out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in out.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"偽の行が現れている: {fake}"


def test_control_normal_hit_prints_fields(capsys, monkeypatch):
    """対照（Red 時点で緑）: 通常の値はそのまま出る。"""
    monkeypatch.setenv("NO_COLOR", "1")
    cli_recall._print_search_human("q", [_hit(path="日本語/b.md")])
    out = capsys.readouterr().out
    assert "日本語/b.md" in out and "report" in out and "label" in out
