"""`c3 update` の 1 行の欄の表示（改行・CR・タブ・C1・双方向制御・ゼロ幅文字を出さない）。

1 行の欄:
- breaking-changes.txt の en / ja
- バージョンの表示（前回・今回）
- deletions の absent / errors / warnings / 削除候補の行
- 削除の確認の前に出す候補の一覧の行

外部入力（breaking-changes.txt・deletions.txt・c3_version.txt）に制御・不可視文字を入れ、
出力に生の文字と偽の行が現れないことを測る。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest

from c3 import cli_update
from c3.cli_update import (
    _apply_deletions,
    _format_deletion_report,
    _load_breaking_changes,
    _print_breaking_changes,
    handle,
)

# LF 以外の制御・不可視文字（CR・タブ・C0・C1・ゼロ幅・行区切り・双方向制御・BOM）。
_BAD_CHARS_RE = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)

# 改行・CR・タブ・ESC・C1・双方向制御・ゼロ幅・行区切りをすべて含む外部由来の値。
_EVIL = "x\r\nFAKE-ROW\ty\x1b[31m\x9b31m\u202eevil\u200b\u2028tail"


@pytest.fixture(autouse=True)
def _no_color(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("c3.cli_update.supports_color", lambda: False)


def _assert_clean(text: str, what: str) -> None:
    bad = _BAD_CHARS_RE.findall(text)
    assert not bad, f"{what}: 生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in text.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"{what}: 偽の行が現れている: {fake}"


def _make_result(**over) -> dict:
    result = {
        "to_delete": [],
        "deleted": [],
        "absent": [],
        "errors": [],
        "warnings": [],
        "cancelled": False,
    }
    result.update(over)
    return result


# ---------------------------------------------------------------------------
# breaking-changes.txt の en / ja（読み込み \u2192 表示）
# ---------------------------------------------------------------------------

def test_breaking_changes_en_ja_emit_no_raw_controls(tmp_path: Path, capsys):
    """行区切りにならない制御・不可視文字（タブ・ESC・C1・双方向・ゼロ幅）を en / ja に入れる。"""
    en = "en\tTAB\x1b[31m\x9b31m\u202eevil\u200b"
    ja = "ja\tTAB\x07\x9b\u2066x\u2069\ufeff"
    (tmp_path / "breaking-changes.txt").write_text(
        f"v2.11.0|{en}|{ja}\n", encoding="utf-8"
    )
    entries, warns = _load_breaking_changes(tmp_path)
    assert len(entries) == 1, f"エントリが読めていない: {warns}"
    _print_breaking_changes(entries, bump="major", prev="1.0.0", curr="2.11.0", parse_warnings=warns)
    captured = capsys.readouterr()
    _assert_clean(captured.out, "stdout")
    _assert_clean(captured.err, "stderr")
    assert "[en] en" in captured.out and "[ja] ja" in captured.out


def test_control_breaking_changes_normal_text_unchanged(tmp_path: Path, capsys):
    """対照: 通常の en / ja（日本語を含む）はそのまま表示される。"""
    (tmp_path / "breaking-changes.txt").write_text(
        "v2.11.0|plain english|日本語の説明\n", encoding="utf-8"
    )
    entries, warns = _load_breaking_changes(tmp_path)
    _print_breaking_changes(entries, bump="major", prev="1.0.0", curr="2.11.0", parse_warnings=warns)
    out = capsys.readouterr().out
    assert "[en] plain english" in out and "[ja] 日本語の説明" in out


# ---------------------------------------------------------------------------
# バージョンの表示
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bump", ["major", "initial"])
def test_version_display_emits_no_raw_controls_on_stdout(bump: str, capsys):
    prev = None if bump == "initial" else "1.0.0" + _EVIL
    _print_breaking_changes([], bump=bump, prev=prev, curr="2.0.0" + _EVIL, parse_warnings=[])
    captured = capsys.readouterr()
    assert captured.out, "ヘッダが出ていない"
    _assert_clean(captured.out, "stdout")


def test_version_display_emits_no_raw_controls_on_downgrade_stderr(capsys):
    _print_breaking_changes(
        [], bump="downgrade", prev="2.0.0" + _EVIL, curr="1.0.0" + _EVIL, parse_warnings=[]
    )
    captured = capsys.readouterr()
    assert captured.err, "downgrade の警告が出ていない"
    _assert_clean(captured.err, "stderr")


# ---------------------------------------------------------------------------
# deletions の absent / errors / warnings / 削除候補の行（_format_deletion_report）
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "field,dry_run",
    [
        ("to_delete", True),
        ("absent", True),
        ("absent", False),
        ("errors", True),
        ("errors", False),
        ("warnings", True),
        ("warnings", False),
    ],
)
def test_deletion_report_lines_emit_no_raw_controls(field: str, dry_run: bool):
    result = _make_result(**{field: [f"agents/evil{_EVIL}.md"]})
    out = _format_deletion_report(result, dry_run=dry_run, assume_yes=False)
    assert "agents/evil" in out, f"対象の行が出力に無い（測定が空振り）: {out!r}"
    _assert_clean(out, f"{field} dry_run={dry_run}")


def test_control_deletion_report_normal_lines_unchanged():
    """対照: 通常の値は 1 行向けの無害化で変わらない。"""
    result = _make_result(
        to_delete=["agents/normal-path.md"],
        absent=["skills/removed.md"],
        errors=["commands/broken.md: permission denied"],
        warnings=["commands/init-only.md: init-only guard"],
    )
    out = _format_deletion_report(result, dry_run=True, assume_yes=False)
    for line in (
        "  - agents/normal-path.md",
        "  - skills/removed.md",
        "  - commands/broken.md: permission denied",
        "  - commands/init-only.md: init-only guard",
    ):
        assert line in out


# ---------------------------------------------------------------------------
# 削除の確認の前に出す候補の一覧
# ---------------------------------------------------------------------------

def test_candidate_list_before_prompt_emits_no_raw_controls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    """Windows ではタブ・ESC を含む名前のファイルを作れないため、実ファイルを作らず、
    検証関数を差し替えて、外部入力の rel（deletions.txt 由来）を持つ候補を一覧へ流す。"""
    claude_root = tmp_path / ".claude"
    claude_root.mkdir()
    victim = claude_root / "victim.md"
    victim.write_text("x", encoding="utf-8")
    monkeypatch.setattr(cli_update, "_validate_deletion_path", lambda rel, root: (victim, None))

    _apply_deletions(
        [f"agents/evil{_EVIL}.md"], claude_root.resolve(), dry_run=False, assume_yes=True
    )
    out = capsys.readouterr().out
    assert "agents/evil" in out, f"候補の行が出力に無い（測定が空振り）: {out!r}"
    _assert_clean(out, "候補の一覧")


# ---------------------------------------------------------------------------
# handle()（外部入力ファイル \u2192 出力）
# ---------------------------------------------------------------------------

def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    template_dir = tmp_path / "fake_template"
    template_dir.mkdir()
    monkeypatch.setattr("c3.cli_update.templates_dir", lambda: template_dir)
    monkeypatch.setattr("c3.cli_update._walk_diff", lambda t, d: [])
    return claude_dir, template_dir


def test_handle_dry_run_with_evil_deletions_and_breaking_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    """deletions.txt（absent の行・warnings の行）と breaking-changes.txt（en / ja）の
    外部入力が、c3 update の出力（stdout・stderr）に生の制御・不可視文字で出ない。"""
    _claude_dir, template_dir = _setup(tmp_path, monkeypatch)
    evil_tail = "\tTAB\x9b31m\u202eevil\u200b"
    (template_dir / "deletions.txt").write_text(
        f"agents/absent{evil_tail}.md\n/abs/path{evil_tail}\n", encoding="utf-8"
    )
    (template_dir / "breaking-changes.txt").write_text(
        f"v2.11.0|en{evil_tail}|ja{evil_tail}\n", encoding="utf-8"
    )
    rc = handle(argparse.Namespace(target=tmp_path, dry_run=True, platform="claude", yes=False))
    assert rc == 0
    captured = capsys.readouterr()
    assert "absent" in captured.out and "abs/path" in captured.out, (
        f"対象の行が出力に無い（測定が空振り）: {captured.out!r}"
    )
    _assert_clean(captured.out, "stdout")
    _assert_clean(captured.err, "stderr")
