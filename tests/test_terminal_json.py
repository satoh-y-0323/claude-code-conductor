"""`c3._terminal.dumps_terminal_json`（端末へ出す JSON の直列化）。

データは生のまま保ち、端末への出口で無害化する。この関数は、値を書き換えずに、
端末の制御に使える文字だけを `\\uXXXX` で出す。

- 出力を `json.loads` で読み戻すと元の値と一致する（キー・値の両方）。
- 出力に、正本の除去集合（`tests.test_verify_wheel.canonical_bmp_removal_set`）の文字が
  生で現れない。`indent` 指定時の構造の改行（LF）と空白だけは除く。
- 正本の集合の外の非 ASCII（日本語・絵文字）はエスケープされず生で出る。
- 孤立したサロゲートは `\\udXXX` で出て、UTF-8 へエンコードできる。

未実装の名前（`dumps_terminal_json`）は、使うテストの中で import する。
"""

from __future__ import annotations

import json

import pytest

from tests.test_verify_wheel import canonical_bmp_removal_set

_LF = 0x0A


def _dumps(obj, **kwargs) -> str:
    from c3._terminal import dumps_terminal_json  # noqa: PLC0415

    return dumps_terminal_json(obj, **kwargs)


def _canonical_chars() -> str:
    return "".join(chr(cp) for cp in sorted(canonical_bmp_removal_set()))


def _evil_obj() -> dict:
    """正本の除去集合の全文字（ESC・C1・DEL・双方向制御・ゼロ幅・BOM・U+2028/9・LF・タブ・CR）を
    キーにも値にも含む入れ子の値。"""
    all_chars = _canonical_chars()
    return {
        "plain": "ok",
        all_chars: ["x" + all_chars + "y", {"k" + all_chars: all_chars}],
        "named\x1b[31m\x9b\u202e\u200b\u2028\u2029\ufeff\x7f\n\t\r": 1,
    }


@pytest.mark.parametrize("kwargs", [{}, {"indent": 2}], ids=["compact", "indent2"])
def test_round_trip_restores_original_value(kwargs):
    obj = _evil_obj()
    assert json.loads(_dumps(obj, **kwargs)) == obj


@pytest.mark.parametrize("kwargs", [{}, {"indent": 2}], ids=["compact", "indent2"])
def test_output_has_no_raw_canonical_characters(kwargs):
    out = _dumps(_evil_obj(), **kwargs)
    allowed = {_LF} if "indent" in kwargs else set()
    raw = sorted({ord(c) for c in out} & (canonical_bmp_removal_set() - allowed))
    assert not raw, f"生の制御・不可視文字が出ている: {[f'U+{c:04X}' for c in raw[:20]]}"


def test_the_evil_input_is_not_vacuous():
    """測定が空振りでないこと: 入力は正本の集合の全文字を含む（出力側の assert が意味を持つ）。"""
    obj = _evil_obj()
    key = next(k for k in obj if len(k) > 20)
    assert {ord(c) for c in key} == set(canonical_bmp_removal_set())


def test_non_ascii_outside_canonical_set_stays_raw():
    """日本語・絵文字は `\\uXXXX` にならず生で出る（ensure_ascii=True で全部を escape する実装は赤）。"""
    obj = {"日本語のキー": "値は日本語です 😀 ひらがな"}
    for kwargs in ({}, {"indent": 2}):
        out = _dumps(obj, **kwargs)
        assert "日本語のキー" in out and "値は日本語です 😀 ひらがな" in out, out
        assert "\\u" not in out, out
        assert json.loads(out) == obj


def test_escapes_use_json_notation_for_dangerous_characters():
    """危険な文字は JSON の表記（`\\u001b` 等）で出る。"""
    out = _dumps({"k": "a\x1b[31mb\u202ec"})
    assert "\\u001b" in out and "\\u202e" in out, out
    assert "\x1b" not in out and "\u202e" not in out


def test_json_own_escapes_for_lf_tab_cr_are_kept():
    """文字列の中の LF・タブ・CR は json 自身が `\\n` `\\t` `\\r` にする（生では出ない）。"""
    out = _dumps({"k": "a\nb\tc\rd"})
    assert "\n" not in out and "\t" not in out and "\r" not in out, repr(out)
    assert json.loads(out) == {"k": "a\nb\tc\rd"}


@pytest.mark.parametrize("kwargs", [{}, {"indent": 2}], ids=["compact", "indent2"])
def test_lone_surrogates_are_escaped_and_encodable(kwargs):
    obj = {"k\ud800": "v\udfff-\ud83d-end", "plain": "ok"}
    out = _dumps(obj, **kwargs)
    assert not [c for c in out if 0xD800 <= ord(c) <= 0xDFFF], "生のサロゲートが出ている"
    assert "\\ud800" in out and "\\udfff" in out and "\\ud83d" in out, out
    out.encode("utf-8")  # errors 既定（strict）で例外にならない
    assert json.loads(out) == obj


def test_indent_structure_keeps_newlines_and_is_valid_json():
    """indent 指定時の構造の改行は残り、JSON として読める。"""
    out = _dumps({"a": [1, 2], "b": {"c": "d"}}, indent=2)
    assert out.count("\n") > 3, repr(out)
    assert json.loads(out) == {"a": [1, 2], "b": {"c": "d"}}


def test_only_indent_keyword_is_accepted():
    """`indent` 以外のキーワード引数は受け付けない（構造を壊す separators 等を渡せない）。"""
    for kwargs in (
        {"sort_keys": True},
        {"separators": (",", ":")},
        {"ensure_ascii": True},
    ):
        with pytest.raises(TypeError):
            _dumps({"a": 1}, **kwargs)


def test_adjacent_surrogates_output_is_safe_for_terminal_and_utf8():
    """上位と下位のサロゲートが隣り合う値でも、出力に生のサロゲート・制御文字が無い。

    JSON の規則で隣り合う上位と下位は 1 文字に結合されるため値の往復は保証しない
    （孤立したサロゲートは C3 の入力元からは届かない）。端末と UTF-8 の安全だけを測る。
    """
    out = _dumps({"k": chr(0xD83D) + chr(0xDE00), "j": "a" + chr(0xDC00) + chr(0xD800)})
    out.encode("utf-8")  # strict。生のサロゲートがあれば UnicodeEncodeError
    assert not any(0xD800 <= ord(c) <= 0xDFFF for c in out), repr(out)
    assert not any(ord(c) < 0x20 for c in out), repr(out)
    json.loads(out)


def test_control_plain_values_equal_json_dumps_without_ensure_ascii():
    """対照（値に危険な文字が無ければ json.dumps(ensure_ascii=False) と同じ出力）。"""
    obj = {"a": "日本語", "n": [1, 2.5, None, True], "s": "x y"}
    for kwargs in ({}, {"indent": 2}):
        assert _dumps(obj, **kwargs) == json.dumps(obj, ensure_ascii=False, **kwargs)
