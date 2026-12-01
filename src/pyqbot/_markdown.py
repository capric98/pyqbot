"""把外来文字转成 Markdown 里原样显示的普通文字。依据见 `docs/errata.md` 里 Markdown 转义与公式的几条。"""

import re

_NBSP = "\u00a0"
_ZWSP = "\u200b"
# 不用反斜杠转义方括号：QQ 把 `\[…\]` 当成块级公式。方括号换掉之后 `](` 不会出现，圆括号就不用动，
# 也就不会产生同样是公式的 `\(…\)`。
_FULLWIDTH = str.maketrans({"[": "［", "]": "］"})
_INLINE = re.compile(r"([\\`*_~<|$&])")
# 裸网址与邮箱里的反斜杠 QQ 会原样显示，所以其中常见的 `_`、`&`、`~` 不转义。邮箱前面的后顾让扫描保持线性。
_AUTOLINK = re.compile(
    r"((?:https?://|www\.)[!-;=?-~]+"
    r"|(?<![A-Za-z0-9._+-])[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)"
)
_IN_AUTOLINK = re.compile(r"([\\`*|$])")
_URL_BRACKETS = str.maketrans({"[": "%5B", "]": "%5D"})
_LINE_BREAK = re.compile(r"(\r\n|\r|\n)")
# QQ 认行首记号比 CommonMark 宽松（`#话题#` 也成了标题），顶格或空格缩进之后的记号一律转义；文档开头另有 BOM。
_START = r"^(\ufeff?[ \t]*"
_BLOCK_MARK = re.compile(_START + r")([#>+=-])")
_TABLE_DELIMITER = re.compile(_START + r":)(-)")  # 没有竖线的单列表格的分隔行，如 `:---`
_ORDERED = re.compile(_START + r"[0-9]{1,9})([.)])(?=[ \t]|$)")
# 只有空格的行是空行，不能改写，否则前后两段会连成一段。
_INDENT = re.compile(r"^(\ufeff?)([ \t]+)(?=[^ \t])")


def escape_markdown(text: str) -> str:
    """转义要拼进 QQ Markdown 正文的外来文字（昵称、用户发来的话、转发的内容），让它显示成原文的样子。

    方括号换成全角的「［］」，行首像有序列表的「1)」换成「1）」，行首缩进换成零宽空格加不断行空格
    （制表符算 4 个），其余会被当成语法的字符加反斜杠。裸网址与邮箱里的 `_`、`&`、`~` 不加反斜杠
    （加了会显示出来），网址里的方括号改成 `%5B`、`%5D`。换行原样保留、按 Markdown 的规则显示，显示出来的
    行数不一定与原文相同。结果只能放在正文的文字里，不能放进链接或图片的地址、代码块与公式。

    Example:
        ```python
        text = f"{pyqbot.escape_markdown(nickname)} 说：{pyqbot.escape_markdown(content)}"
        await message.reply(markdown=text)
        ```
    """
    parts = _LINE_BREAK.split(text)
    parts[::2] = map(_escape_line, parts[::2])
    return "".join(parts)


def _escape_line(line: str) -> str:
    parts = _AUTOLINK.split(line)
    parts[::2] = (_INLINE.sub(r"\\\1", part.translate(_FULLWIDTH)) for part in parts[::2])
    parts[1::2] = (_IN_AUTOLINK.sub(r"\\\1", p.translate(_URL_BRACKETS)) for p in parts[1::2])
    line = _BLOCK_MARK.sub(r"\1\\\2", "".join(parts))
    line = _TABLE_DELIMITER.sub(r"\1\\\2", line)
    line = _ORDERED.sub(lambda m: m[1] + ("\\." if m[2] == "." else "）"), line)
    return _INDENT.sub(_indent, line)


def _indent(match: re.Match[str]) -> str:
    # 行首缩进 4 格会成代码块，macOS 客户端连不断行空格也算缩进；先垫一个零宽空格，行首就不是空白了。
    return match[1] + _ZWSP + match[2].replace("\t", _NBSP * 4).replace(" ", _NBSP)
