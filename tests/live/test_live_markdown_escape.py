"""Markdown 外来文字的转义与行内小图实测：`pyqbot.escape_markdown()` 的结果在手机与 macOS 客户端是否都原样显示。

要回答的问题（结论记进 `docs/errata.md`）：

- 用反斜杠转义的圆括号 `\\(…\\)` 在手机上是否也成了公式（方括号的已由截图确认），macOS 上是否原样显示反斜杠。
- `escape_markdown()` 的结果在两端是否都原样显示：行内符号、行首记号、缩进；`\\&`、行首 `\\=` 平台接不接受。
- 全角方括号后面紧跟圆括号（`［e］(f)`）会不会被判 40034006（之前的 40034006 是群聊主动消息，这次是单聊被动回复）。
- 单个换行、连续空行、只有空格的行在两端怎么显示；缩进换成零宽空格加不断行空格之后 macOS 上还会不会成代码块。
- 裸网址与邮箱经 `escape_markdown()` 之后与原样相比，显示的文字、能不能点、点开的地址对不对。
- 和文字在同一行的小图（如表情）能不能显示在行内，20～40px 的宽高是否照写的显示。

测试用户在单聊里发编号（发「帮助」看 `VARIANTS`），机器人把这种的各段合成一条普通 Markdown 消息回复，带原文的几种
再用纯文本把转义前的原文发一遍，方便对照。整条被平台明确拒绝时，发「编号.段号」（如「3.5」）单独发那一段，找出是哪一段；
不自动逐段重发，以免被动回复的次数用完后的拒绝被当成内容的问题。手机与 macOS 客户端各看一遍，发「看 编号 手机 说明」
「看 编号 mac 说明」记下。全部做完发「结束」，没有发「结束」就超时的算没做完。

运行前提见 `AGENTS.md`「实测」：每次都要先取得用户同意；消耗一次网关连接，所以还要 `LIVE_GATEWAY=1`。
`LIVE_WAIT_SECONDS`（默认 1800）是连上网关后等测试用户操作完的秒数。运行方式：
`LIVE_GATEWAY=1 uv run --env-file .env pytest -m live --no-cov tests/live/test_live_markdown_escape.py -s --log-cli-level=WARNING`。

结果追加到 `.cache/live/markdown_escape.txt`；错误文案里有 openid，已被 git 忽略、只留在本机。
"""

import asyncio
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest

import pyqbot

pytestmark = pytest.mark.live

OUTPUT = Path(__file__).parents[2] / ".cache" / "live" / "markdown_escape.txt"
_logger = logging.getLogger("pyqbot.live")

# 境内图站上一张 96×96 的表情图，2026-11-30 核对过能下载。
EMOJI = "https://i0.hdslb.com/bfs/emote/3087d273a78ccaff4bb1e9972e2ba2a7583c9f11.png"


@dataclass(frozen=True)
class Variant:
    """一种写法：`segments` 是各段 Markdown，合成一条发出；`original` 不为空时随后用纯文本发出，供对照。"""

    label: str
    segments: tuple[str, ...]
    original: str = ""


def escaped(label: str, samples: list[str]) -> Variant:
    """每个样例转义后各成一段，原文也各成一段。"""
    segments = tuple(pyqbot.escape_markdown(sample) for sample in samples)
    return Variant(label, segments, "\n\n".join(samples))


def image(size: int) -> str:
    return f"![doge #{size}px #{size}px]({EMOJI})"


INLINE_SAMPLES = [
    "[doge][笑哭] 连着两个方括号",
    "今天(周一)直播，价格(5 元)，(x+1)",
    "*星号* **双星号** _下划线_ __双下划线__ snake_case_name",
    "~波浪~ ~~删除线~~ `反引号` ``两个反引号``",
    r"C:\path\to 与 \(x\) 与 \[y\] 与段末的反斜杠\ ",
    "<b>标签</b> <https://example.com> a < b > c",
    "a|b|c",
    "$5 与 $E=mc^2$ 与 $$x$$",
    "&amp; &lt; &copy; &#91;",
    "x^2^ 与 H~2~O 与 ==高亮== 与 ++插入++",
    ":smile: @所有人 #话题# !感叹号",
]
LINE_START_SAMPLES = [
    "# 井号加空格",
    "## 两个井号",
    "#话题# 顶格",
    "> 大于号",
    ">> 两个大于号",
    "- 减号加空格",
    "+ 加号加空格",
    "* 星号加空格",
    "1. 数字加点",
    "2) 数字加右括号",
    "3.14 圆周率",
    "- [x] 任务列表",
    "[^1]: 脚注定义的样子",
    "[公告]: 引用定义的样子",
    ": 冒号加空格",
    "<div>HTML 块</div>",
    "```代码块开头",
    "~~~波浪线代码块开头",
    "上一行\n===",
    "上一行\n---",
    "---",
    "***",
    "___",
    "| 表头 | 表头 |\n| --- | --- |\n| 单元格 | 单元格 |",
    "标题\n:---\n内容",
]
MULTILINE = (
    "第一行\n第二行，上面只有一个换行\n\n第四行，上面空一行\n\n\n第七行，上面空两行\n"
    "    四个空格缩进，上面没有空行\n\n    四个空格缩进，上面有空行\n\t制表符缩进\n  两个空格缩进\n"
    "行末有反斜杠\\\n下一行\n  \n上面一行只有两个空格"
)
LINK_SAMPLES = [
    "[e](f)",
    "[链接文字](不是网址)",
    "[链接文字] (不是网址)",
    "![图片文字](不是网址)",
    "[网址](https://example.com)",
]
URL_SAMPLES = [
    "https://example.com/a_b_c?x=1&y=2",
    "看这里https://example.com/x_y，后面的字",
    "www.example.com/a_b",
    "写信给 dev_ops@example.com",
    "https://example.com/q?a[]=1",
    "https://example.com/a_b_ 末尾是下划线",
]

VARIANTS: dict[int, Variant] = {
    1: Variant(
        "对照：用反斜杠转义括号的旧写法",
        (
            "文字\\[带\\_下划线的文字\\]",
            "今天\\(周一\\)直播",
            "\\(x+1\\)",
            "\\[x+1\\]",
            "(x+1) 与 [x+1]",
        ),
        "文字[带_下划线的文字]\n\n今天(周一)直播\n\n(x+1)\n\n[x+1]\n\n(x+1) 与 [x+1]",
    ),
    2: escaped("行内符号", INLINE_SAMPLES),
    3: escaped("行首记号", LINE_START_SAMPLES),
    4: Variant("换行与缩进（整段一起转义）", (pyqbot.escape_markdown(MULTILINE),), MULTILINE),
    5: escaped("链接的样子（全角方括号后接圆括号）", LINK_SAMPLES),
    6: Variant(
        "裸网址与邮箱，转义与原样对照",
        tuple(
            segment
            for sample in URL_SAMPLES
            for segment in (f"转义 {pyqbot.escape_markdown(sample)}", f"原样 {sample}")
        ),
        "\n\n".join(URL_SAMPLES),
    ),
    7: Variant(
        "行内小图（表情）",
        (
            f"对照，单独一行、原图大小：\n\n{image(96)}",
            f"对照，单独一行、28px：\n\n{image(28)}",
            f"20px：前面的字{image(20)}后面的字",
            f"28px：前面的字{image(28)}后面的字",
            f"40px：前面的字{image(40)}后面的字",
            f"连续两个：{image(28)}{image(28)}后面的字",
            f"{image(28)}在行首",
            f"会折行的长文字：{'很长的一段文字' * 5}{image(28)}{'很长的一段文字' * 5}",
            f"单个换行之后：\n{image(28)}后面的字",
            f"> 引用块里：前面的字{image(28)}后面的字",
            f"**加粗**{image(28)}{pyqbot.escape_markdown('[转义的文字]')}",
        ),
    ),
}
CLIENTS = ("手机", "mac")
HELP = (
    "pyqbot 转义与行内小图实测，发编号：\n"
    + "\n".join(f"{number}：{variant.label}" for number, variant in VARIANTS.items())
    + "\n手机与 macOS 客户端各看一遍：1 看括号是不是成了公式、反斜杠显示没有；2～6 看每段是否与纯文本原文一致"
    + "（多出或少了反斜杠、符号成了格式、整行不见）；6 还要点一下网址与邮箱，看打开的地址；"
    + "7 看图是否在行内、大小、和文字的对齐"
    + "\n编号.段号：整条被拒时单独发那一段，如 3.5"
    + "\n看 编号 手机 说明 / 看 编号 mac 说明：记下观察\n结束：断开"
)


@pytest.fixture
def wait_seconds() -> float:
    if os.environ.get("LIVE_GATEWAY") != "1":
        pytest.skip("需要显式设置 LIVE_GATEWAY=1：用例消耗一次网关连接")
    return float(os.environ.get("LIVE_WAIT_SECONDS", "1800"))


@pytest.fixture
def openid() -> str:
    value = os.environ.get("TEST_USER_OPENID")
    if not value:
        pytest.skip("缺少环境变量 TEST_USER_OPENID：用 uv run --env-file .env 运行")
    return value


def note(title: str, value: object) -> None:
    line = f"{title}: {json.dumps(value, ensure_ascii=False, default=str)}"
    _logger.warning("%s", line)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("a", encoding="utf-8") as report:
        report.write(line + "\n")


def describe(error: pyqbot.QQBotError) -> dict[str, object]:
    return {
        "type": type(error).__name__,
        "status_code": getattr(error, "status_code", None),
        "err_code": error.err_code,
        "message": error.message,
        "trace_id": error.trace_id,
        "outcome_unknown": error.outcome_unknown,
    }


def verdict(value: object) -> str:
    """一个结果的短写法：被拒的只写错误码；结果不明的、没有错误码的另外写明。"""
    if isinstance(value, dict):
        error = cast(dict[str, object], value)
        if error["outcome_unknown"]:
            return f"结果不明（{error['type']}，{error['err_code']}）"
        if error["err_code"] is None:
            return f"失败（{error['type']}）"
        return f"被拒（{error['err_code']}）"
    return str(value)


def rejected(value: object) -> bool:
    """平台明确拒绝了这条消息（带错误码、确定没有生效）。"""
    if not isinstance(value, dict):
        return False
    error = cast(dict[str, object], value)
    return error["err_code"] is not None and not error["outcome_unknown"]


async def test_markdown_escape_variants(
    app_id: str, app_secret: str, openid: str, wait_seconds: float
) -> None:
    """测试用户依次发 1～7，每种在手机与 macOS 客户端各看一遍并发「看 编号 客户端 说明」，最后发「结束」。"""
    bot = pyqbot.Bot(app_id, app_secret)
    results: dict[str, dict[str, object]] = {}
    outcome: dict[str, object] = {}

    @bot.on_c2c_message
    async def on_message(message: pyqbot.C2CMessage) -> None:
        if message.user_openid != openid:
            return
        command, *args = message.content.strip().split() or [""]
        number, _, index = command.partition(".")
        if number.isdigit() and int(number) in VARIANTS and (not index or index.isdigit()):
            key = command
            variant = VARIANTS[int(number)]
            if index:
                result = await run_segment(int(number), int(index), variant, message)
            else:
                result = await run(int(number), variant, message)
            results[key] = result
            note(f"variant.{key}", result)
            summary = "；".join(
                f"{name} {verdict(value)}" for name, value in result.items() if name != "label"
            )
            if rejected(result.get("整条")):
                summary += f"。整条被拒，可以发「{number}.段号」单独发某一段（共 {len(variant.segments)} 段）"
            await reply(message, f"pyqbot：{key} 发完了。{summary}")
        elif command == "看" and args and args[0].isdigit():
            client = args[1] if len(args) > 1 and args[1].lower() in CLIENTS else None
            remark = " ".join(args[2:] if client else args[1:])
            note("observe", {"variant": int(args[0]), "client": client, "remark": remark})
            await reply(message, f"pyqbot：记下了（第 {args[0]} 种，{client or '没写客户端'}）")
        elif command == "帮助":
            await reply(message, HELP)
        elif command == "结束":
            done = "、".join(sorted(results))
            await reply(message, f"pyqbot：转义实测结束，做过的：{done or '无'}")
            outcome["finished"] = True
            await bot.close()

    async def reply(message: pyqbot.C2CMessage, text: str) -> None:
        try:
            await message.reply(text)
        except pyqbot.QQBotError as error:
            note("reply_failed", {"text": text[:40], "error": describe(error)})

    async def send(message: pyqbot.C2CMessage, markdown: str) -> object:
        try:
            await message.reply(markdown=markdown)
        except pyqbot.QQBotError as error:
            return describe(error)
        return "被接受"

    async def run(number: int, variant: Variant, message: pyqbot.C2CMessage) -> dict[str, object]:
        result: dict[str, object] = {"label": variant.label}
        head = f"第 {number} 种：{variant.label}"
        result["整条"] = await send(message, "\n\n".join((head, *variant.segments)))
        if variant.original:
            try:
                await message.reply(f"原文：\n{variant.original}")
                result["原文"] = "已发"
            except pyqbot.QQBotError as error:
                result["原文"] = describe(error)
        return result

    async def run_segment(
        number: int, index: int, variant: Variant, message: pyqbot.C2CMessage
    ) -> dict[str, object]:
        result: dict[str, object] = {"label": f"{variant.label}，第 {index} 段"}
        if not 1 <= index <= len(variant.segments):
            return result | {"段": f"没有这一段（共 {len(variant.segments)} 段）"}
        segment = variant.segments[index - 1]
        result["段"] = await send(message, f"第 {number} 种第 {index} 段：\n\n{segment}")
        return result

    async with bot:
        try:
            async with asyncio.timeout(wait_seconds):
                await bot.start()
        except TimeoutError:
            outcome["timeout"] = f"{wait_seconds} 秒内没有等到「结束」"

    note("markdown_escape_variants", outcome | {"results": results})
    assert outcome.get("finished"), outcome
