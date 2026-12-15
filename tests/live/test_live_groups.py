"""群管理与入群自动审批策略的实测。运行前须用户提供测试群，每次都要同意，群管理每项单独同意。

每个用例都要求环境变量 `TEST_GROUP_OPENID`（用户提供的测试群，机器人在群里；可由
`test_live_events.py::test_group_add_robot` 取得），没有就 skip。多数接口是内邀能力或仅限白名单机器人（实测 `err_code` 40012010），
禁言与入群申请要求机器人是群管理员（40011030）；不满足时用例以 `APIError` 失败，失败本身也是要记下的结论。

只读用例（群信息、机器人状态、群公告、成员、黑名单、禁言状态、入群申请、策略列表）只要 `TEST_GROUP_OPENID`。
会改动群或机器人配置的用例另要 `LIVE_GROUP_WRITE=1`，各自还要下面注明的环境变量。
运行方式 `uv run --env-file .env pytest -m live --no-cov tests/live/test_live_groups.py`。
确认 `docs/errata.md` 里与群管理有关的待实测项。
"""

import logging
import os
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import pyqbot

pytestmark = pytest.mark.live

_logger = logging.getLogger("pyqbot.live")
_clients: list[pyqbot.Client] = []


def note(title: str, value: object) -> None:
    """记下要人核对的结果：WARNING 级别，pytest 默认会显示。平台可能回显凭证，写日志前去掉。"""
    text = repr(value)
    for client in _clients:
        text = client._redact_secrets(text)  # pyright: ignore[reportPrivateUsage]  实测复用 SDK 的脱敏
    _logger.warning("%s: %s", title, text)


def env(name: str, why: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.skip(f"缺少环境变量 {name}：{why}")
    return value


@pytest.fixture
def group() -> str:
    return env("TEST_GROUP_OPENID", "须用户提供测试群并单独同意，可能需要白名单")


@pytest.fixture
def write_allowed(group: str) -> str:
    if os.environ.get("LIVE_GROUP_WRITE") != "1":
        pytest.skip("会改动群或机器人配置：须用户单独同意后设 LIVE_GROUP_WRITE=1")
    return group


@pytest.fixture
async def client(app_id: str, app_secret: str) -> AsyncGenerator[pyqbot.Client]:
    async with pyqbot.Client(app_id, app_secret) as client:
        _clients.append(client)
        try:
            yield client
        finally:
            _clients.remove(client)


# ---- 只读 ----


async def test_get_group(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意，可能需要白名单。应看到：打印的群名、人数与客户端里一致。"""
    info = await client.groups.get(group)

    note("群信息", info)
    assert info.group_openid in (None, group)


async def test_get_bot_state(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意，可能需要白名单。

    应看到：`member_role` 与机器人在群里的实际身份一致，`admin_permissions` 与群设置里给机器人的权限一致。
    """
    state = await client.groups.get_bot_state(group)

    note("机器人状态", state)
    assert state.member_role is not None


async def test_iter_announcements(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意；文档说仅白名单机器人可用。

    应看到：条数、类型、置顶与发布时间与群里的公告一致，有入群须知时它排在最前。正文、发布人等平台给的文字
    不记进日志。
    """
    announcements = [item async for item in client.groups.iter_announcements(group)]

    summary = [
        (item.type and item.type.name, item.pinned, item.publish_time, len(item.images))
        for item in announcements
    ]
    note("群公告（类型、置顶、发布时间、图片数）", summary)


async def test_iter_members_and_get_member(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意，可能需要白名单。

    应看到：成员数与 `get()` 的人数一致（超过 30 人时说明 `cursor` 放在查询串里能翻页）；
    第一个成员单独查到的信息与列表里相同。
    """
    members = [member async for member in client.groups.iter_members(group)]
    info = await client.groups.get(group)

    note("成员数 / 群人数", (len(members), info.group_member_num))
    assert members
    assert len({m.member_openid for m in members}) == len(members)  # 翻页没有重复
    assert await client.groups.get_member(group, members[0].member_openid) == members[0]


async def test_get_member_seen_in_a_message(client: pyqbot.Client, group: str) -> None:
    """只读。成员列表没有权限时，用 @ 过机器人的成员（记在 `.cache/live/test_group.env`）查单个成员。"""
    seen = Path(__file__).parents[2] / ".cache" / "live" / "test_group.env"
    prefix = "# @ 机器人的成员："
    lines = seen.read_text(encoding="utf-8").splitlines() if seen.exists() else []
    # 行尾可能有人工加的备注（昵称、身份），openid 只取第一段
    members = dict.fromkeys(
        line.removeprefix(prefix).split()[0] for line in lines if line.startswith(prefix)
    )
    if not members:
        pytest.skip("还没有 @ 过机器人的成员：先跑 test_live_events.py::test_group_at_message")
    for member in members:
        try:
            note("单个成员", await client.groups.get_member(group, member))
        except pyqbot.APIError as error:
            note("单个成员：被拒", (error.err_code, error.message))


async def test_iter_blacklist(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意，可能需要白名单。应看到：与群设置里的黑名单一致（可能为空）。"""
    users = [user async for user in client.groups.iter_blacklist(group)]

    note("黑名单", users)


async def test_get_mute_settings(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意，机器人须是管理员。

    应看到：全员禁言的模式与群设置一致；不发请求体的 GET 也能成功（文档示例带了 `{}`）。
    """
    settings = await client.groups.get_mute_settings(group)

    note("禁言状态", settings)
    assert settings.global_rule.mode is not None


async def test_iter_join_requests(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意，机器人须是管理员。应看到：与群里待审批的申请一致（可能为空）。"""
    requests = [request async for request in client.groups.iter_join_requests(group)]

    note("入群申请", requests)


async def test_iter_strategies(client: pyqbot.Client, group: str) -> None:
    """须用户提供测试群并单独同意。应看到：机器人现有的入群自动审批策略（可能为空）。"""
    strategies = [strategy async for strategy in client.join_strategies.iter_strategies()]

    note("策略", strategies)


# ---- 写入 ----


@asynccontextmanager
async def undo_on_failure(undo: Callable[[], Awaitable[object]]) -> AsyncGenerator[None]:
    """块里失败时用 `undo` 恢复测试前的状态；`undo` 自己再失败只记下，不盖住原来的失败。"""
    try:
        yield
    except BaseException:
        try:
            await undo()
        except pyqbot.QQBotError as exc:
            note("清理失败，须人工恢复", exc)
        raise


async def muted_openids(client: pyqbot.Client, group: str) -> set[str]:
    return {m.member_openid for m in (await client.groups.get_mute_settings(group)).members}


async def test_mute_update_then_unmute(client: pyqbot.Client, write_allowed: str) -> None:
    """须用户单独同意；机器人须是管理员，`TEST_GROUP_MEMBER_OPENID` 是群里一个没在禁言中的普通成员。

    应看到：该成员先被禁言约 2 分钟，随即改为约 5 分钟（`update`），最后解除。
    确认 `update` 能改写到期时间，以及 `del` 带空串能否立即解除。中途失败也会解除禁言。
    """
    group = write_allowed
    member = env("TEST_GROUP_MEMBER_OPENID", "群里一个可以被禁言的普通成员")
    if member in await muted_openids(client, group):
        pytest.skip("该成员已在禁言中，用例结束时没法恢复原来的到期时间")

    async with undo_on_failure(lambda: client.groups.unmute_members(group, member)):
        await client.groups.mute_members(group, member, timedelta(minutes=2))
        await client.groups.update_member_mutes(
            group, member, datetime.now(UTC) + timedelta(minutes=5)
        )
        muted = {m.member_openid: m for m in (await client.groups.get_mute_settings(group)).members}
        expire_at = muted[member].mute_expire_at
        assert expire_at is not None
        assert expire_at > datetime.now(UTC) + timedelta(minutes=3)
        await client.groups.unmute_members(group, member)

    assert member not in await muted_openids(client, group)


async def test_mute_twice_with_add(client: pyqbot.Client, write_allowed: str) -> None:
    """须用户单独同意；前提同 `test_mute_update_then_unmute`。

    应看到：该成员被禁言约 2 分钟，随即再 `add` 一次改为约 5 分钟，最后解除。
    确认对已禁言的成员再次 `add` 是报错，还是等同于 `update`（结果记进 `docs/errata.md`）。
    """
    group = write_allowed
    member = env("TEST_GROUP_MEMBER_OPENID", "群里一个可以被禁言的普通成员")
    if member in await muted_openids(client, group):
        pytest.skip("该成员已在禁言中，用例结束时没法恢复原来的到期时间")

    async with undo_on_failure(lambda: client.groups.unmute_members(group, member)):
        await client.groups.mute_members(group, member, timedelta(minutes=2))
        await client.groups.mute_members(group, member, timedelta(minutes=5))
        muted = {m.member_openid: m for m in (await client.groups.get_mute_settings(group)).members}
        note("再次 add 之后", muted[member])
        await client.groups.unmute_members(group, member)


async def test_blacklist_add_only_works_for_users_outside_the_group(
    client: pyqbot.Client, write_allowed: str
) -> None:
    """须用户单独同意，可能需要白名单；`TEST_GROUP_MEMBER_OPENID` 是群里一个不在黑名单的普通成员。

    应看到：群黑名单没有变化。文档说在群里的用户不能拉黑，确认是部分失败（`fail_openids`）
    还是整个请求报错；万一拉黑成功，用例失败并把他移出黑名单。
    """
    group = write_allowed
    member = env("TEST_GROUP_MEMBER_OPENID", "群里的一个普通成员")
    if member in {user.member_openid async for user in client.groups.iter_blacklist(group)}:
        pytest.skip("该成员已在黑名单里")

    async with undo_on_failure(lambda: client.groups.remove_from_blacklist(group, member)):
        with pytest.raises(pyqbot.PartialFailureError) as caught:
            await client.groups.add_to_blacklist(group, member)

    assert caught.value.failed_ids == (member,)


async def test_remove_member_and_blacklist(client: pyqbot.Client, write_allowed: str) -> None:
    """须用户单独同意，可能需要白名单；`TEST_GROUP_REMOVABLE_OPENID` 是同意被移出的群成员。

    默认只移出、不拉黑：查、改黑名单要另外开通，拉黑后可能没法再移出黑名单。`LIVE_REMOVE_BLACKLIST=1` 时
    移出后拉黑，再移出黑名单；移出接口的拉黑选项已从文档删去，所以分两步。他原本就在黑名单里时不跑，拉黑请求
    本身失败时也不清理（没生效就无须清理，结果不明时由人核对黑名单），免得移掉别人加的记录；只在拉黑成功之后的
    核对失败时尝试移出黑名单，最后那次移出黑名单失败也不重试。移出群无法撤销，需要时由人重新申请或拉回群。
    """
    group = write_allowed
    member = env("TEST_GROUP_REMOVABLE_OPENID", "同意被移出测试群的成员")
    blacklisting = os.environ.get("LIVE_REMOVE_BLACKLIST") == "1"
    if blacklisting:
        listed = {user.member_openid async for user in client.groups.iter_blacklist(group)}
        assert member not in listed, "他已经在黑名单里，换一个成员或先由人移出黑名单"
    await client.groups.remove_members(group, member)
    if not blacklisting:
        note("移出（不拉黑）", "被接受")
        return

    await client.groups.add_to_blacklist(group, member)
    async with undo_on_failure(lambda: client.groups.remove_from_blacklist(group, member)):
        blacklisted = {user.member_openid async for user in client.groups.iter_blacklist(group)}
        assert member in blacklisted
    await client.groups.remove_from_blacklist(group, member)


async def test_decline_a_join_request(client: pyqbot.Client, write_allowed: str) -> None:
    """须用户单独同意；机器人须是管理员，`TEST_GROUP_APPLICANT_OPENID` 已申请加入测试群。

    应看到：申请人收到拒绝，理由为「pyqbot 实测」，且没有被拉黑。
    """
    group = write_allowed
    applicant = env("TEST_GROUP_APPLICANT_OPENID", "正在申请加入测试群的用户")

    async for request in client.groups.iter_join_requests(group):
        if request.member_openid == applicant:
            await client.groups.decline_join_request(
                group,
                applicant,
                join_request_id=request.join_request_id,
                reason="pyqbot 实测",
            )
            return
    pytest.fail("待审批的申请里没有 TEST_GROUP_APPLICANT_OPENID")


async def test_join_strategy_lifecycle(client: pyqbot.Client, write_allowed: str) -> None:
    """须用户单独同意：会在机器人上建一个策略（默认停用，`LIVE_STRATEGY_ENABLED=1` 时启用；每个机器人最多 20 个），
    用例结束（含中途失败）时删除。

    应看到：策略列表里出现备注为「pyqbot 实测」的停用策略，修改与白名单操作生效，最后被删除。
    确认 `group_ids` 在响应里是整数还是字符串、`expire_at` 的秒精度与时区是否原样保存。
    """
    group = write_allowed
    expire_at = datetime.now(UTC).replace(microsecond=0) + timedelta(days=1)

    enabled = (
        os.environ.get("LIVE_STRATEGY_ENABLED") == "1"
    )  # 启用后「执行」才有意义；白名单只有虚拟号
    strategy = await client.join_strategies.create(
        group_openids=group, enabled=enabled, expire_at=expire_at, remark="pyqbot 实测"
    )
    async with undo_on_failure(lambda: client.join_strategies.delete(strategy)):
        note("创建的响应", strategy)
        assert strategy.enabled is enabled
        await client.join_strategies.update(strategy, remark="pyqbot 实测（已修改）")
        whitelist = await client.join_strategies.add_whitelist_users(strategy, [10001, "10002"])
        assert whitelist.whitelist_user_count is not None
        await client.join_strategies.remove_whitelist_users(strategy, 10002)
        listed = {s.strategy_id: s async for s in client.join_strategies.iter_strategies()}
        note("新建的策略", listed[strategy.strategy_id])
        assert listed[strategy.strategy_id].remark == "pyqbot 实测（已修改）"
        assert listed[strategy.strategy_id].expire_at == expire_at
        try:  # 2026-11-16 停用的策略、机器人不是管理员时报 50105002，只记下
            await client.join_strategies.execute(strategy)
            note("execute", f"被接受（策略{'启用' if enabled else '停用'}）")
        except pyqbot.APIError as error:
            note("execute 失败", (error.err_code, error.message))
        await client.join_strategies.delete(strategy)


async def test_proactive_group_message(client: pyqbot.Client, group: str) -> None:
    """不带 `msg_id` 往测试群发一条主动消息「pyqbot：群主动消息实测」。

    `allow_proactive_msg` 为 false 时被拒（2026-11-16，40034105）；群里打开主动消息后应被接受。
    """
    note("allow_proactive_msg", (await client.groups.get_bot_state(group)).allow_proactive_msg)
    try:
        sent = await client.groups.send_message(group, "pyqbot：群主动消息实测")
        note("群主动消息：被接受", sent.id)
    except pyqbot.APIError as error:
        note("群主动消息：被拒", (error.err_code, error.message))


async def test_at_everyone(client: pyqbot.Client, write_allowed: str) -> None:
    """须用户单独同意，另要 `LIVE_AT_EVERYONE=1`：会提醒群里所有人，每个群每天只能发一次。

    主动发一条文本「pyqbot 实测：<qqbot-at-everyone />」。应看到：群成员收到 @全体成员 的提醒；
    文档要求机器人是管理员。当天已经发过时报 40034142（文档写的是 304019）。
    """
    if os.environ.get("LIVE_AT_EVERYONE") != "1":
        pytest.skip("会提醒群里所有人：须用户单独同意后设 LIVE_AT_EVERYONE=1")
    try:
        sent = await client.groups.send_message(
            write_allowed, "pyqbot 实测：<qqbot-at-everyone /> 每个群每天只能发一次"
        )
        note("@全体成员：被接受", sent.id)
    except pyqbot.APIError as error:
        note("@全体成员：被拒", (error.err_code, error.message))
        raise
