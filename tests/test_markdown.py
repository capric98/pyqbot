import pytest

import pyqbot

NBSP = "\u00a0"
BOM = "\ufeff"
ZWSP = "\u200b"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", ""),
        ("普通文字，没有符号", "普通文字，没有符号"),
        ("[doge]", "［doge］"),
        ("[文字](不是网址)", "［文字］(不是网址)"),
        ("![图](不是网址)", "!［图］(不是网址)"),
        ("今天(周一)直播", "今天(周一)直播"),
        ("*星号* _下划线_ ~波浪~ `反引号`", r"\*星号\* \_下划线\_ \~波浪\~ \`反引号\`"),
        (r"C:\path\to", r"C:\\path\\to"),
        (r"\(x\) 与 \[y\]", r"\\(x\\) 与 \\［y\\］"),
        ("<b>标签</b> a|b $5 &amp;", r"\<b>标签\</b> a\|b \$5 \&amp;"),
        ("1.5 倍、x^2、#话题# 都在行中间", "1.5 倍、x^2、#话题# 都在行中间"),
        ("末尾两个空格  ", "末尾两个空格  "),
        ("a\u2028# b", "a\u2028# b"),
    ],
)
def test_inline_text(text: str, expected: str) -> None:
    assert pyqbot.escape_markdown(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://example.com/a_b_c?x=1&y=2", "https://example.com/a_b_c?x=1&y=2"),
        ("见 www.example.com/~user/a_b。", "见 www.example.com/~user/a_b。"),
        ("看这里https://example.com/x_y，*重点*", r"看这里https://example.com/x_y，\*重点\*"),
        ("https://example.com/a*b|c$d`e", r"https://example.com/a\*b\|c\$d\`e"),
        ("https://example.com/q?a[]=1", "https://example.com/q?a%5B%5D=1"),
        ("写信给 dev_ops+bot@example.com.", "写信给 dev_ops+bot@example.com."),
        ("a_b_c@没有域名 与 https:// 与 www.", r"a\_b\_c@没有域名 与 https:// 与 www."),
        ("<https://example.com/a_b>", r"\<https://example.com/a_b>"),
    ],
)
def test_bare_urls_and_emails_keep_common_characters(text: str, expected: str) -> None:
    assert pyqbot.escape_markdown(text) == expected


def test_long_text_without_at_sign_is_scanned_in_linear_time() -> None:
    assert pyqbot.escape_markdown("a" * 200_000) == "a" * 200_000


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("# 不是标题", r"\# 不是标题"),
        ("###### 六个井号", r"\###### 六个井号"),
        ("#", r"\#"),
        ("#话题#", r"\#话题#"),
        ("####### 七个井号", r"\####### 七个井号"),
        ("> 不是引用", r"\> 不是引用"),
        (">没有空格也是引用", r"\>没有空格也是引用"),
        ("> - 引用里的列表", r"\> - 引用里的列表"),
        ("- 不是列表", r"\- 不是列表"),
        ("+ 也不是", r"\+ 也不是"),
        ("-", r"\-"),
        ("* 也不是", r"\* 也不是"),
        ("-1 与 +1", r"\-1 与 +1"),
        ("=5", r"\=5"),
        ("-=-", r"\-=-"),
        ("---", r"\---"),
        ("- - -", r"\- - -"),
        ("--  ", r"\--  "),
        ("===  ", r"\===  "),
        (":---", r":\---"),
        (":---:", r":\---:"),
        ("---:", r"\---:"),
        ("-:", r"\-:"),
        (":-1", r":\-1"),
        (": 冒号", ": 冒号"),
        ("1. 不是有序列表", r"1\. 不是有序列表"),
        ("12.", r"12\."),
        ("123456789) 九位", "123456789） 九位"),
        ("2) 也不是", "2） 也不是"),
        ("1.5 倍", "1.5 倍"),
        ("2024)年", "2024)年"),
        ("1234567890. 超过 9 位不是列表", "1234567890. 超过 9 位不是列表"),
        ("１. 全角数字不是列表", "１. 全角数字不是列表"),
        ("- [x] 任务", r"\- ［x］ 任务"),
        ("[^1]: 脚注", "［^1］: 脚注"),
        # 不断行空格、全角空格不是缩进，后面的记号不构成语法（实测见 errata）。
        ("\u30001) 全角空格之后", "\u30001) 全角空格之后"),
        (f"{NBSP}1) 不断行空格之后", f"{NBSP}1) 不断行空格之后"),
        (f"{NBSP}- 不断行空格之后", f"{NBSP}- 不断行空格之后"),
        (f"{BOM}# 开头有 BOM", f"{BOM}\\# 开头有 BOM"),
        (f"{BOM}    开头有 BOM 再缩进", f"{BOM}{ZWSP}{NBSP * 4}开头有 BOM 再缩进"),
    ],
)
def test_line_start_marks(line: str, expected: str) -> None:
    assert pyqbot.escape_markdown(line) == expected


def test_every_line_is_escaped_and_line_breaks_are_kept() -> None:
    text = "# a\n- b\r\n> c\r1. d\n\n标题\n===\n普通"
    assert pyqbot.escape_markdown(text) == "\\# a\n\\- b\r\n\\> c\r1\\. d\n\n标题\n\\===\n普通"


def test_leading_indent_becomes_zero_width_and_no_break_spaces() -> None:
    text = "    四个空格\n\t制表符\n  - 缩进的列表\n 2) 缩进的有序列表\n中间  的空格"
    assert pyqbot.escape_markdown(text) == (
        f"{ZWSP}{NBSP * 4}四个空格\n{ZWSP}{NBSP * 4}制表符\n{ZWSP}{NBSP * 2}\\- 缩进的列表\n"
        f"{ZWSP}{NBSP}2） 缩进的有序列表\n中间  的空格"
    )


def test_blank_lines_made_of_spaces_stay_blank() -> None:
    assert pyqbot.escape_markdown("a\n \t\nb") == "a\n \t\nb"
