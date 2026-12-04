"""`c3._terminal` の無害化関数 2 本の除去集合（正本 `_TERMINAL_SANITIZE_RE` との突合）。

- `sanitize_terminal_line`（1 行表示向け）: 除去集合が正本と U+0000-U+FFFF 全域で一致する。
- `sanitize_terminal_text`（複数行向け）: 正本から LF・タブだけを除いた集合（残すのは LF・タブ）
  と一致する。CR は行頭へ戻って既出の表示を上書きできるため除かれる。
- 通常の文字（日本語・ZWJ を含まない絵文字・ASCII 記号）は両関数とも変えない（対照）。

正本の読み込みと全域走査は `tests/test_verify_wheel.py` の `canonical_bmp_removal_set` を使う。
"""

from __future__ import annotations

from c3._terminal import (
    sanitize_terminal_field,
    sanitize_terminal_line,
    sanitize_terminal_text,
)
from tests.test_verify_wheel import (
    _SANITIZE_COMPARE_DOMAIN,
    canonical_bmp_removal_set,
)

# 複数行向けが残す文字: LF(0x0A) とタブ(0x09)。
_KEPT_WHITESPACE = frozenset({0x0A, 0x09})

# ZWJ（U+200D）を含まない通常文字。
_ORDINARY = "日本語のテキスト ABC xyz 012 !\"#$%&'()*+,-./:;<=>?@[]^_`{|}~ 😀🎉 ひらがな カタカナ"


def _removed_set(func) -> frozenset[int]:
    return frozenset(cp for cp in _SANITIZE_COMPARE_DOMAIN if func(chr(cp)) == "")


def test_line_sanitizer_matches_canonical_over_whole_bmp():
    canonical = canonical_bmp_removal_set()
    removed = _removed_set(sanitize_terminal_line)
    only_canonical = sorted(canonical - removed)
    only_impl = sorted(removed - canonical)
    assert not only_canonical and not only_impl, (
        f"正本のみ {len(only_canonical)} 件: {[f'U+{c:04X}' for c in only_canonical[:20]]} / "
        f"実装のみ {len(only_impl)} 件: {[f'U+{c:04X}' for c in only_impl[:20]]}"
    )


def test_text_sanitizer_is_canonical_minus_lf_tab():
    expected = canonical_bmp_removal_set() - _KEPT_WHITESPACE
    removed = _removed_set(sanitize_terminal_text)
    only_expected = sorted(expected - removed)
    only_impl = sorted(removed - expected)
    assert not only_expected and not only_impl, (
        f"正本-{{LF,TAB}} のみ {len(only_expected)} 件: "
        f"{[f'U+{c:04X}' for c in only_expected[:20]]} / "
        f"実装のみ {len(only_impl)} 件: {[f'U+{c:04X}' for c in only_impl[:20]]}"
    )


def test_text_sanitizer_removes_cr_but_keeps_lf_and_tab():
    """複数行向けは CR を除き LF・タブを残す（CRLF は LF だけになり、行は保たれる）。"""
    assert sanitize_terminal_text("a\nb\tc\rd") == "a\nb\tcd"
    assert sanitize_terminal_text("l1\r\nl2") == "l1\nl2"


def test_text_sanitizer_keeps_lf_and_tab():
    """対照: LF・タブは複数行向けが残す。"""
    assert sanitize_terminal_text("a\nb\tc") == "a\nb\tc"


def test_control_ordinary_characters_unchanged_by_text_sanitizer():
    """対照: 通常文字は複数行向けで変わらない。"""
    assert sanitize_terminal_text(_ORDINARY) == _ORDINARY


def test_ordinary_characters_unchanged_by_line_sanitizer():
    """対照: 通常文字は 1 行向けで変わらない。"""
    assert sanitize_terminal_line(_ORDINARY) == _ORDINARY


def test_field_sanitizer_accepts_non_strings_like_line_of_str():
    """1 行の欄向けは、非文字列（int・Path・None）を str() にして 1 行向けと同じ結果にする。"""
    from pathlib import PurePosixPath  # noqa: PLC0415

    for v in (12, PurePosixPath("a/b\x1b[31mc"), None, "x\ny\x1b"):
        assert sanitize_terminal_field(v) == sanitize_terminal_line(str(v))
    assert sanitize_terminal_field(None) == "None"
