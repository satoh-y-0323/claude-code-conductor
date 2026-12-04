"""Shared terminal helpers for c3 CLI subcommands.

Used by the c3 CLIs (cli_*.py, question.py, mcp_server.py, adapters.py) to keep
terminal-facing logic in one place:

- ``supports_color`` / ``strip_ansi`` / ``sanitize_terminal_line`` /
  ``sanitize_terminal_text`` / ``sanitize_terminal_field``: ANSI
  color support detection, escape-sequence stripping, and sanitization of
  untrusted text before printing.
- ``dumps_terminal_json``: serializes JSON bound for the terminal. Call this
  instead of calling ``json.dumps`` directly for terminal output.
- ``stdin_is_interactive_console``: console-attachment detection for stdin
  (whether an interactive console is really attached, as opposed to a NUL /
  pipe / file redirection).
"""

from __future__ import annotations

import json
import os
import re
import sys


# CSI sequences with final byte 'm' (color / SGR). Other escape sequences
# (e.g. \033c reset, OSC \033]0;...\007 title) are not handled by _strip_ansi
# and would skew column-width calculations if they appeared in cell text.
_CSI_M_RE = re.compile(r"\033\[[0-9;]*m")

# 端末へ出す前に除去する文字の集合（1 か所の定義）。
# 正本は ``.claude/hooks/_hook_utils.py`` の ``_TERMINAL_SANITIZE_RE``。src/c3 は
# 配布物の hooks へ import で依存しないため、ここへ複製している。同一性は
# tests/test_terminal_sanitize.py が U+0000-U+FFFF 全域で正本と突き合わせて守る。
#   - C0 + DEL + C1（ESC・CSI 0x9b・NEL U+0085 を含む）
#   - U+200B-U+200F ゼロ幅・LRM / RLM、U+2028 / U+2029 行区切り、
#     U+202A-U+202E 双方向埋め込み・上書き、U+2066-U+2069 双方向 isolate、U+FEFF BOM
# 非 ASCII のコードポイントは chr() で連結して書く。
_C0_BODY = "\x00-\x1f"
_REST_BODY = (
    "\x7f-\x9f"
    + chr(0x200B) + "-" + chr(0x200F)
    + chr(0x2028) + chr(0x2029)
    + chr(0x202A) + "-" + chr(0x202E)
    + chr(0x2066) + "-" + chr(0x2069)
    + chr(0xFEFF)
)

# 1 行の欄向け: 集合をそのまま除去する（LF・タブ・CR も除く）。
_LINE_DISALLOWED_RE = re.compile("[" + _C0_BODY + _REST_BODY + "]")

# 複数行向け: 同じ集合から LF・タブだけを残す（CR は行頭へ戻って上書きできるため除く）。
# 残す文字を引く形にして、C0 の範囲を 1 か所の定義に保つ。
# tests が参照する非公開名のため、この名前を維持する。
_DISALLOWED_CONTROL_RE = re.compile(
    "(?![\n\t])[" + _C0_BODY + _REST_BODY + "]"
)


def supports_color() -> bool:
    """Return True if stdout supports ANSI color sequences.

    Honors the NO_COLOR environment variable (https://no-color.org/) and
    requires stdout to be a TTY.
    """
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    return True


def strip_ansi(s: str) -> str:
    """Remove ANSI CSI 'm' (SGR / color) sequences for visible-width calc.

    Note: handles only ``\\033[...m`` style sequences. Other escape sequences
    such as cursor movement (``\\033[H``), screen clear (``\\033[2J``), or
    OSC title-set are intentionally not stripped here because the cells we
    measure should never contain them.
    """
    return _CSI_M_RE.sub("", s)


def sanitize_terminal_line(s: str) -> str:
    """1 行の欄に出す外部由来の文字列から、制御・表示偽装文字をすべて除去する。

    除去集合は正本 ``_TERMINAL_SANITIZE_RE``（C0 + DEL + C1 + ゼロ幅 + 行区切り +
    双方向制御 + BOM）と同じ。LF・CR・タブも除くため、偽の行・偽の表の行を作れない。
    複数行の本文には ``sanitize_terminal_text`` を使う。値が ``str`` 以外のときは
    ``sanitize_terminal_field`` を使う（``str`` ならこの関数）。
    """
    if not s:
        return s
    return _LINE_DISALLOWED_RE.sub("", s)


def sanitize_terminal_text(s: str) -> str:
    """複数行の外部由来テキストから、制御・表示偽装文字を除去する。

    除去集合は ``sanitize_terminal_line`` と同じ集合から LF・タブだけを残したもの。
    ESC・CSI・NEL・U+2028 / U+2029・ゼロ幅・双方向制御・BOM に加え CR も除き
    （行頭へ戻って既出の行を上書きできるため）、改行（LF）とタブだけを保つ。
    """
    if not s:
        return s
    return _DISALLOWED_CONTROL_RE.sub("", s)


# 孤立したサロゲート。json.dumps(ensure_ascii=False) はそのまま出力し、端末へ書くと
# UnicodeEncodeError になる。JSON の直列化の出口だけで置き換える。
_SURROGATE_RE = re.compile("[" + chr(0xD800) + "-" + chr(0xDFFF) + "]")


def _escape_json_char(m: "re.Match[str]") -> str:
    # 4 桁の小文字 16 進。JSON の \u エスケープ（BMP 内なので 1 つで足りる）
    return "\\u%04x" % ord(m.group(0))


def sanitize_terminal_field(value: object) -> str:
    """1 行の欄に出す値（文字列以外も可）を ``str()`` にして 1 行向けに無害化する。

    ``sanitize_terminal_line(str(value))`` と同じ結果を返す（None は "None" のまま）。
    使い分け: 値が既に ``str`` なら ``sanitize_terminal_line``、``str`` 以外
    （int・Path・例外・None 等）を 1 行の欄に出すときはこちらを使う。
    """
    return sanitize_terminal_line(str(value))


def dumps_terminal_json(obj: object, *, indent: int | None = None) -> str:
    """端末へ出す JSON を直列化する。

    ``json.dumps(obj, ensure_ascii=False, indent=indent)`` の結果から、複数行向けの
    除去集合（``_DISALLOWED_CONTROL_RE``）に当たる文字と孤立サロゲートを JSON の
    ``\\uXXXX`` 表記に置き換える。JSON の文字列の中の LF・タブは json 自身がエスケープ済みで、
    生で残る LF・タブは構造の空白だけなので残す。

    往復の約束: 有効な Unicode の文字列（孤立したサロゲートを含まない）は ``json.loads``
    で元の値に戻る。孤立したサロゲートは端末と UTF-8 の安全のため ``\\uXXXX`` にするが、
    上位と下位が隣り合うと JSON の規則で 1 文字に結合されるため、値の往復は保証しない
    （Python 標準の ``json.dumps`` でも同じ）。
    """
    text = json.dumps(obj, ensure_ascii=False, indent=indent)
    text = _DISALLOWED_CONTROL_RE.sub(_escape_json_char, text)
    return _SURROGATE_RE.sub(_escape_json_char, text)


def stdin_is_interactive_console() -> bool:
    """Return True only when stdin is attached to a real interactive console.

    Windows の CRT ``_isatty()``（``sys.stdin.isatty()`` の内部実装）は対象ハンドルが
    ``FILE_TYPE_CHAR`` かどうかしか見ておらず、NUL デバイス（``subprocess.DEVNULL`` /
    ``NUL`` リダイレクト）もコンソールと同じ ``FILE_TYPE_CHAR`` に分類されるため
    誤って True を返す（実測: debug-analysis-20260814-011032.md）。
    Windows では ``GetConsoleMode``（実コンソールハンドルに対してのみ成功する
    Win32 API）で実際のコンソール接続を確認し、NUL・パイプ・ファイルいずれの
    リダイレクトも False として扱う。POSIX は ``isatty()`` が ``/dev/null`` に
    対して標準どおり正しく False を返すためそのまま使う。

    関数全体を ``except Exception`` で包み、内部でどの分岐がどの例外型を投げても
    送出せず False を返す (fail-closed)。POSIX 分岐の ``sys.stdin.isatty()`` は
    ``sys.stdin`` が None のケース (pythonw.exe / PyInstaller --windowed など) で
    ``AttributeError`` を投げうるが、これを呼び出し元へ伝播させると
    ``c3 ask`` の「exit 1」契約が破れる (SR-R-001 / CR-E-001)。呼び出し位置ごとに
    try/except を足すのではなく、ここ一箇所へ集約して将来の呼び出し箇所追加にも
    自動的に効かせる。``KeyboardInterrupt`` / ``SystemExit`` は ``BaseException``
    直属で ``Exception`` を継承しないため握り潰さない (Ctrl-C は従来どおり伝播)。
    """
    try:
        if os.name == "nt":
            return _windows_console_attached()
        return sys.stdin.isatty()
    except Exception:
        return False


def _windows_console_attached() -> bool:
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        handle = msvcrt.get_osfhandle(0)
        kernel32 = ctypes.windll.kernel32
        kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        mode = wintypes.DWORD()
        return bool(kernel32.GetConsoleMode(wintypes.HANDLE(handle), ctypes.byref(mode)))
    except Exception:
        # 判定不能ならすべて非対話扱いに倒す (fail-closed)。answer_questions() 経由の
        # 呼び出し位置も含め、想定外の例外型で対話ゲートを突破させない。
        return False
