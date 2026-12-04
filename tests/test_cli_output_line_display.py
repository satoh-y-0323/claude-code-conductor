"""外部由来の文字列を端末へ出す CLI の無害化（c3 ask・c3 list-*・c3 plan）と、
版の検証（scripts/extract_breaking_changes.py の `_SEMVER_RE`）。

- `c3 ask`（`src/c3/question.py` の `_render_question`・`_select_with_line_input`）:
  header・選択肢の label・description は 1 行の欄、question 本文は複数行を許す欄。
  外部由来の制御・不可視文字が生で出ず、選択肢の行を偽装できない。
- `c3 list-*`（`src/c3/cli_list.py`）: ファイル名の stem・summary。
- `c3 plan validate` / `c3 plan waves`: plan-report 由来の値を含むエラーの行。
  `src/c3/plan_validator.py` の現物では、これらの値はすべて `!r`（repr）で埋め込まれ、
  制御・不可視文字は `\\x..` / `\\u....` の表記に変わって出る。このため下の c3 plan のテストは
  この性質の回帰を見張る対照（repr を外す変更で赤になる）。
- `scripts/extract_breaking_changes.py`: 版の検証が全角数字を拒否する
  （`cli_update._compare_versions` と読み手の解釈を揃える）。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
from pathlib import Path

import pytest

from c3 import cli, cli_list, question
from c3.question import Option, Question

# LF 以外の制御・不可視文字（CR・タブ・C0・C1・ゼロ幅・行区切り・双方向制御・BOM）。
_BAD_CHARS_RE = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)

# 改行・CR・タブ・ESC・C1・双方向制御・ゼロ幅・行区切りをすべて含む外部由来の値。
_EVIL_TAIL = "\ty\x1b[31m\x9b31m\u202eevil\u200b\u2028tail"
# 次の行に FAKE-ROW が現れる値（改行・CR・行区切りで行を偽装する）。
_EVIL_LINE = "x\r\nFAKE-ROW" + _EVIL_TAIL


def _assert_clean(text: str, what: str) -> None:
    bad = _BAD_CHARS_RE.findall(text)
    assert not bad, f"{what}: 生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in text.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"{what}: 偽の行が現れている: {fake}"


# ---------------------------------------------------------------------------
# c3 ask
# ---------------------------------------------------------------------------

def _evil_question(*, multi_select: bool = False) -> Question:
    return Question(
        question="Q1\nQ2\r\x1b[31m\x9b31m\u202eevil\u200b\u2028end",
        options=(
            Option(label="opt-a" + _EVIL_LINE, description="desc-a" + _EVIL_LINE),
            Option(label="opt-b" + _EVIL_LINE, description="desc-b" + _EVIL_LINE),
        ),
        header="HDR" + _EVIL_LINE,
        multi_select=multi_select,
    )


@pytest.mark.parametrize("multi_select", [False, True])
def test_render_question_emits_no_raw_controls(multi_select: bool, capsys):
    question._render_question(_evil_question(multi_select=multi_select), 0, {0})
    out = capsys.readouterr().out
    assert "opt-a" in out and "desc-a" in out and "HDR" in out, f"描画が空振り: {out!r}"
    _assert_clean(out, "_render_question")
    # question 本文は複数行を許す: LF は改行として残る。
    assert "Q1\nQ2" in out, f"question 本文の LF が残っていない: {out!r}"


def test_line_input_prompt_emits_no_raw_controls_and_keeps_selection(
    monkeypatch: pytest.MonkeyPatch, capsys
):
    monkeypatch.setattr("builtins.input", lambda _prompt="": "2")
    selected = question._select_with_line_input(_evil_question())
    assert selected == (1,), "回答の値・選択の番号は変わらない"
    err = capsys.readouterr().err
    assert "opt-b" in err and "desc-b" in err, f"描画が空振り: {err!r}"
    _assert_clean(err, "_select_with_line_input")
    assert "Q1\nQ2" in err, f"question 本文の LF が残っていない: {err!r}"


def test_control_render_question_normal_text_unchanged(capsys):
    """対照: 通常の header・question・label・description（日本語・複数行の本文）は変わらない。"""
    q = Question(
        question="質問1行目\n質問2行目",
        options=(Option(label="はい", description="進める"), Option(label="いいえ")),
        header="確認",
    )
    question._render_question(q, 0, {0})
    out = capsys.readouterr().out
    assert "確認" in out and "質問1行目\n質問2行目" in out
    assert "1. はい - 進める" in out and "2. いいえ" in out


# ---------------------------------------------------------------------------
# c3 list-*
# ---------------------------------------------------------------------------

def _list_root(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / ".claude" / "agents").mkdir(parents=True)
    return root


def test_list_summary_emits_no_raw_controls(tmp_path: Path, capsys):
    """summary（description・H1）は外部由来の 1 行の欄。"""
    root = _list_root(tmp_path)
    agents = root / ".claude" / "agents"
    (agents / "front.md").write_text(
        "---\ndescription: sum-front" + _EVIL_LINE.replace("\r\n", "\u2028") + "\n---\n# T\n",
        encoding="utf-8",
    )
    (agents / "h1.md").write_text(
        "# sum-h1" + _EVIL_LINE.replace("\r\n", "\u2028") + "\n", encoding="utf-8"
    )
    rc = cli_list.handle(argparse.Namespace(kind="agents", target=root))
    assert rc == 0
    out = capsys.readouterr().out
    assert "sum-front" in out and "sum-h1" in out, f"summary が出ていない: {out!r}"
    _assert_clean(out, "c3 list-agents の summary")


def test_list_file_name_stem_emits_no_raw_controls(tmp_path: Path, capsys):
    """ファイル名の stem（C1・双方向制御・ゼロ幅。どの OS でもファイル名にできる文字）。"""
    root = _list_root(tmp_path)
    (root / ".claude" / "agents" / "stem\x9b31m\u202eevil\u200b.md").write_text(
        "# t\n", encoding="utf-8"
    )
    rc = cli_list.handle(argparse.Namespace(kind="agents", target=root))
    assert rc == 0
    out = capsys.readouterr().out
    assert "stem" in out, f"stem が出ていない: {out!r}"
    _assert_clean(out, "c3 list-agents の stem")


def test_control_list_normal_names_and_summary_unchanged(tmp_path: Path, capsys):
    """対照: 通常の名前・summary（日本語）はそのまま出る。"""
    root = _list_root(tmp_path)
    (root / ".claude" / "agents" / "dev-agent.md").write_text(
        "---\ndescription: 開発を行う\n---\n# T\n", encoding="utf-8"
    )
    cli_list.handle(argparse.Namespace(kind="agents", target=root))
    out = capsys.readouterr().out
    assert "dev-agent" in out and "開発を行う" in out


# ---------------------------------------------------------------------------
# c3 plan validate / waves（plan-report 由来の値を含むエラーの行）
# ---------------------------------------------------------------------------

def _plan_root(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / ".claude" / "agents").mkdir(parents=True)
    (root / ".claude" / "agents" / "dev.md").write_text("# dev\n", encoding="utf-8")
    (root / ".claude" / "reports").mkdir(parents=True)
    return root


def _write_evil_plan(root: Path) -> Path:
    evil = json.dumps(_EVIL_LINE)  # JSON の文字列は YAML の二重引用文字列として読める
    frontmatter = (
        f"po_plan_version: {evil}\n"
        "tasks:\n"
        f"  - id: {evil}\n"
        f"    agent: {evil}\n"
        f"    prompt: {evil}\n"
        f"    depends_on: [{json.dumps(_EVIL_LINE + 'dep')}]\n"
    )
    path = root / ".claude" / "reports" / "plan-report-evil.md"
    path.write_text(f"---\n{frontmatter}---\n# p\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("sub", ["validate", "waves"])
def test_control_plan_errors_emit_no_raw_controls(
    sub: str, tmp_path: Path, capsys
):
    """対照: plan-report 由来の値（po_plan_version・task id・agent・depends_on）を含む
    エラーの行に生の制御・不可視文字が出ない。"""
    root = _plan_root(tmp_path)
    rc = cli.main(["plan", sub, str(_write_evil_plan(root))])
    assert rc == 2
    captured = capsys.readouterr()
    assert "po_plan_version" in captured.err and "agent" in captured.err, (
        f"エラーの行が出ていない（測定が空振り）: {captured.err!r}"
    )
    _assert_clean(captured.err, f"c3 plan {sub} の stderr")


# ---------------------------------------------------------------------------
# scripts/extract_breaking_changes.py の版の検証（書き手と読み手の解釈を揃える）
# ---------------------------------------------------------------------------

def _load_extract_module():
    path = Path(__file__).resolve().parent.parent / "scripts" / "extract_breaking_changes.py"
    spec = importlib.util.spec_from_file_location("_extract_breaking_changes_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "bad", ["\uff11.0.0", "1.\uff10.0", "1.0.\uff10", "1.0.0\uff11"]
)
def test_extract_semver_rejects_fullwidth_digits(bad: str):
    module = _load_extract_module()
    assert module._SEMVER_RE.fullmatch(bad) is None, f"全角数字を版として受け付けている: {bad!r}"


def test_extract_load_recorded_versions_skips_fullwidth_digit_versions(tmp_path: Path):
    module = _load_extract_module()
    bc = tmp_path / "breaking-changes.txt"
    bc.write_text(
        "v\uff11.0.0|en|ja\nv2.12.0|en|ja\nv1.\uff10.0|en|ja\n", encoding="utf-8"
    )
    assert module._load_recorded_versions(bc) == {"2.12.0"}


def test_control_extract_semver_accepts_ascii_digits():
    """対照: ASCII の数字の版は従来どおり受け付ける。"""
    module = _load_extract_module()
    for ok in ("2.88.0", "10.0.12", "0.0.0"):
        assert module._SEMVER_RE.fullmatch(ok), ok
    assert module._SEMVER_RE.fullmatch("2.88") is None
    assert module._SEMVER_RE.fullmatch("2.88.0-rc1") is None
