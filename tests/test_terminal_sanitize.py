"""`c3._terminal` の無害化関数 2 本の除去集合（正本 `_TERMINAL_SANITIZE_RE` との突合）。

- `sanitize_terminal_line`（1 行表示向け・新設）: 除去集合が正本と U+0000–U+FFFF 全域で一致する。
- `sanitize_terminal_text`（複数行向け）: 正本から LF・タブ・CR を除いた集合と一致する。
- 通常の文字（日本語・ZWJ を含まない絵文字・ASCII 記号）は両関数とも変えない（対照）。

正本の読み込みと全域走査は `tests/test_verify_wheel.py` の `canonical_bmp_removal_set` を使う。
未実装の `sanitize_terminal_line` は各テスト関数の中で import する（収集エラー回避）。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_verify_wheel import (  # noqa: E402
    _SANITIZE_COMPARE_DOMAIN,
    canonical_bmp_removal_set,
)

from c3._terminal import sanitize_terminal_text  # noqa: E402

_KEPT_WHITESPACE = frozenset({0x0A, 0x09, 0x0D})

# ZWJ（U+200D）を含まない通常文字。
_ORDINARY = "日本語のテキスト ABC xyz 012 !\"#$%&'()*+,-./:;<=>?@[]^_`{|}~ 😀🎉 ひらがな カタカナ"


def _removed_set(func) -> frozenset[int]:
    return frozenset(cp for cp in _SANITIZE_COMPARE_DOMAIN if func(chr(cp)) == "")


def test_line_sanitizer_matches_canonical_over_whole_bmp():
    from c3._terminal import sanitize_terminal_line  # noqa: PLC0415

    canonical = canonical_bmp_removal_set()
    removed = _removed_set(sanitize_terminal_line)
    only_canonical = sorted(canonical - removed)
    only_impl = sorted(removed - canonical)
    assert not only_canonical and not only_impl, (
        f"正本のみ {len(only_canonical)} 件: {[f'U+{c:04X}' for c in only_canonical[:20]]} / "
        f"実装のみ {len(only_impl)} 件: {[f'U+{c:04X}' for c in only_impl[:20]]}"
    )


def test_text_sanitizer_is_canonical_minus_lf_tab_cr():
    expected = canonical_bmp_removal_set() - _KEPT_WHITESPACE
    removed = _removed_set(sanitize_terminal_text)
    only_expected = sorted(expected - removed)
    only_impl = sorted(removed - expected)
    assert not only_expected and not only_impl, (
        f"正本-{{LF,TAB,CR}} のみ {len(only_expected)} 件: "
        f"{[f'U+{c:04X}' for c in only_expected[:20]]} / "
        f"実装のみ {len(only_impl)} 件: {[f'U+{c:04X}' for c in only_impl[:20]]}"
    )


def test_text_sanitizer_keeps_lf_tab_cr():
    """対照（Red 時点で緑）: 複数行向けは LF・タブ・CR を残す。"""
    assert sanitize_terminal_text("a\nb\tc\rd") == "a\nb\tc\rd"


def test_control_ordinary_characters_unchanged_by_text_sanitizer():
    """対照（Red 時点で緑）。"""
    assert sanitize_terminal_text(_ORDINARY) == _ORDINARY


def test_ordinary_characters_unchanged_by_line_sanitizer():
    """関数未実装の間は ImportError で赤。通常文字を変えない性質は実装後に測る。"""
    from c3._terminal import sanitize_terminal_line  # noqa: PLC0415

    assert sanitize_terminal_line(_ORDINARY) == _ORDINARY
