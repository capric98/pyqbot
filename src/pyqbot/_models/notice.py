"""单聊与群聊的通知类事件：好友、主动消息开关、机器人进出群及其设置与权限、群成员、入群申请、订阅消息。

官方文档在 `autogen/event/` 下，文件名即事件名的小写。整数秒的 `timestamp` 保持 `int`，理由见 `docs/design.md`「事件」。
"""

from datetime import datetime

import msgspec

from .._gateway.intents import Intents
from .._model import Model, OpenIntEnum, OpenStrEnum
from .event import C2CReplyTarget, Event, GroupReplyTarget
from .message import C2CMessage, GroupMemberRole, GroupMessage, SentMessage
from .send import Card, Keyboard, Markdown, Media

# ---- 单聊 ----


class FriendAddScene(OpenIntEnum):
    """用户添加机器人为好友的来源（`FriendAdd.scene`）。

    Attributes:
        DEFAULT: 缺省。
        SEARCH_ALL: 网络搜索的「全部」页。
        SEARCH_BOT: 网络搜索的「机器人」页。
        GROUP: 群。
        QZONE: QQ 空间。
        PROFILE_SHARE_INSIDE: 在 QQ 内分享的资料页。
        PROFILE_SHARE_OUTSIDE: 在 QQ 外分享的资料页。
        LINK_INSIDE: 开发者生成的分享链接，在 QQ 内打开；`scene_param` 是链接的 `callback_data`。
        LINK_OUTSIDE: 开发者生成的分享链接，在 QQ 外打开；同上。
    """

    DEFAULT = 1000
    SEARCH_ALL = 1001
    SEARCH_BOT = 1002
    GROUP = 1003
    QZONE = 1004
    PROFILE_SHARE_INSIDE = 2001
    PROFILE_SHARE_OUTSIDE = 2002
    LINK_INSIDE = 2003
    LINK_OUTSIDE = 2004


class FriendAuthor(Model):
    """好友事件里的用户信息。"""

    union_openid: str | None = None


class _UserNotice(Event):
    # 单聊通知共有的字段；timestamp 是 Unix 秒。
    timestamp: int | None = None
    openid: str


class _C2CReplyNotice(_UserNotice, C2CReplyTarget):
    async def reply(
        self,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        keyboard: Keyboard | None = None,
        media: Media | None = None,
        card: Card | None = None,
        quote: str | SentMessage | C2CMessage | None = None,
    ) -> SentMessage:
        """用事件 ID 被动回复这个用户，`event_id` 与 `msg_seq` 由 SDK 填写；参数同 `client.users.send_message()`。

        对应官方接口 `POST /v2/users/{user_openid}/messages`。

        Raises:
            APIError: 平台拒绝发送，例如事件 ID 已过期（`err_code` 为 40034026）。
            NetworkError: 没有拿到平台的响应。
            ValueError: 内容参数的组合不合法，或事件没有事件 ID。
            RuntimeError: 事件不是 `Bot` 分发来的（没有绑定客户端），或客户端已关闭。
        """
        client = self._bound_client()
        return await client.users.send_message(
            self.openid,
            content,
            markdown=markdown,
            keyboard=keyboard,
            media=media,
            card=card,
            quote=quote,
            reply_to=self,
        )


class FriendAdd(_C2CReplyNotice):
    """用户添加机器人为好友，对应事件 `FRIEND_ADD`。可以用 `reply()` 被动回复。

    Attributes:
        openid: 用户的 openid，即单聊的 `user_openid`。
        timestamp: 添加时间，Unix 秒。
        scene: 从哪里添加的。
        scene_param: 开发者分享链接里的 `callback_data`，用来区分来源；没有时为空串。实测经分享链接添加时
            `scene` 是 `DEFAULT`，以它为准。
        short_code: 添加时用的分享链接的短链 code。
        author: 用户信息，含 `union_openid`（实测为空串）。

    Example:
        ```python
        @bot.on_friend_add
        async def welcome(event: pyqbot.FriendAdd) -> None:
            await event.reply("欢迎")
        ```
    """

    event_name = "FRIEND_ADD"
    intent = Intents.GROUP_AND_C2C_EVENT

    scene: FriendAddScene | None = None
    scene_param: str = ""
    short_code: str | None = None
    author: FriendAuthor = msgspec.field(default_factory=FriendAuthor)


class FriendDel(_UserNotice):
    """用户删除机器人好友，对应事件 `FRIEND_DEL`。

    Attributes:
        openid: 用户的 openid。
        timestamp: 删除时间，Unix 秒。
        author: 用户信息，含 `union_openid`；官方示例里没有。
    """

    event_name = "FRIEND_DEL"
    intent = Intents.GROUP_AND_C2C_EVENT

    author: FriendAuthor = msgspec.field(default_factory=FriendAuthor)


class C2CMsgReject(_UserNotice):
    """用户在机器人资料卡关闭了主动消息，对应事件 `C2C_MSG_REJECT`。之后不能再向他发主动消息。

    Attributes:
        openid: 用户的 openid。
        timestamp: 操作时间，Unix 秒。
    """

    event_name = "C2C_MSG_REJECT"
    intent = Intents.GROUP_AND_C2C_EVENT


class C2CMsgReceive(_C2CReplyNotice):
    """用户在机器人资料卡打开了主动消息，对应事件 `C2C_MSG_RECEIVE`。可以用 `reply()` 被动回复。

    Attributes:
        openid: 用户的 openid。
        timestamp: 操作时间，Unix 秒。
    """

    event_name = "C2C_MSG_RECEIVE"
    intent = Intents.GROUP_AND_C2C_EVENT


# ---- 群：机器人进出、主动消息开关 ----


class _GroupNotice(Event):
    timestamp: int | None = None
    group_openid: str
    op_member_openid: str | None = None


class _GroupReplyNotice(_GroupNotice, GroupReplyTarget):
    async def reply(
        self,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        keyboard: Keyboard | None = None,
        media: Media | None = None,
        card: Card | None = None,
        quote: str | SentMessage | GroupMessage | None = None,
    ) -> SentMessage:
        """用事件 ID 被动回复这个群，`event_id` 与 `msg_seq` 由 SDK 填写；参数同 `client.groups.send_message()`。

        对应官方接口 `POST /v2/groups/{group_openid}/messages`。

        Raises:
            APIError: 平台拒绝发送，例如事件 ID 已过期（`err_code` 为 40034026）。
            NetworkError: 没有拿到平台的响应。
            ValueError: 内容参数的组合不合法，或事件没有事件 ID。
            RuntimeError: 事件不是 `Bot` 分发来的（没有绑定客户端），或客户端已关闭。
        """
        client = self._bound_client()
        return await client.groups.send_message(
            self.group_openid,
            content,
            markdown=markdown,
            keyboard=keyboard,
            media=media,
            card=card,
            quote=quote,
            reply_to=self,
        )


class GroupAddRobot(_GroupReplyNotice):
    """机器人被拉进群，对应事件 `GROUP_ADD_ROBOT`。可以用 `reply()` 被动回复。

    Attributes:
        group_openid: 群的 openid。
        op_member_openid: 拉机器人进群的成员。
        timestamp: 加入时间，Unix 秒。
        union_group_openid: 跨应用统一的群 openid，机器人绑定了第三方应用时才有。
    """

    event_name = "GROUP_ADD_ROBOT"
    intent = Intents.GROUP_AND_C2C_EVENT

    union_group_openid: str | None = None


class GroupDelRobot(_GroupNotice):
    """机器人被移出群，对应事件 `GROUP_DEL_ROBOT`。

    Attributes:
        group_openid: 群的 openid。
        op_member_openid: 移出机器人的成员。
        timestamp: 移出时间，Unix 秒。
        union_group_openid: 跨应用统一的群 openid，机器人绑定了第三方应用时才有。
    """

    event_name = "GROUP_DEL_ROBOT"
    intent = Intents.GROUP_AND_C2C_EVENT

    union_group_openid: str | None = None


class GroupMsgReject(_GroupNotice):
    """群管理员在机器人资料页关闭了主动消息，对应事件 `GROUP_MSG_REJECT`。

    Attributes:
        group_openid: 群的 openid。
        op_member_openid: 操作的管理员。
        timestamp: 操作时间，Unix 秒。
    """

    event_name = "GROUP_MSG_REJECT"
    intent = Intents.GROUP_AND_C2C_EVENT


class GroupMsgReceive(_GroupReplyNotice):
    """群管理员在机器人资料页打开了主动消息，对应事件 `GROUP_MSG_RECEIVE`。可以用 `reply()` 被动回复。

    Attributes:
        group_openid: 群的 openid。
        op_member_openid: 操作的管理员。
        timestamp: 操作时间，Unix 秒。
    """

    event_name = "GROUP_MSG_RECEIVE"
    intent = Intents.GROUP_AND_C2C_EVENT


# ---- 群：机器人的接收范围、主动消息与管理员权限 ----


class RecvMsgSetting(OpenStrEnum):
    """机器人在群里接收哪些消息（`GroupBotState.recv_msg_setting` 等）。

    Attributes:
        ALL: 全部消息。
        ONLY_MENTION: 只有 @ 机器人的消息。
        MENTION_AND_CONTEXT: @ 机器人的消息及其上下文。
    """

    ALL = "all"
    ONLY_MENTION = "only_mention"
    MENTION_AND_CONTEXT = "mention_and_context"


class AdminPermission(OpenStrEnum):
    """机器人当群管理员时的一项权限。

    Attributes:
        REMOVE_MEMBER: 移出群成员。
        RECALL_OTHERS_MESSAGE: 撤回其他成员的消息。
        AT_ALL_MEMBERS: @全体成员。
    """

    REMOVE_MEMBER = "remove_member"
    RECALL_OTHERS_MESSAGE = "recall_others_message"
    AT_ALL_MEMBERS = "at_all_members"


class AdminPermissionStatus(Model):
    """一项管理员权限是否经群主授权给了机器人。

    Attributes:
        permission: 哪一项权限。
        group_authorized: 群主是否授权机器人使用它。
    """

    permission: AdminPermission
    group_authorized: bool | None = None


class AdminPermissionChange(Model):
    """一项管理员权限的变更。

    Attributes:
        permission: 哪一项权限。
        enabled: 变更后是否开启。
    """

    permission: AdminPermission
    enabled: bool | None = None


class _GroupBotNotice(_GroupNotice):
    bot_openid: str | None = None


class GroupBotProactiveMsgChange(_GroupBotNotice):
    """群主或管理员打开或关闭了机器人在群里的主动消息，对应事件 `GROUP_BOT_PROACTIVE_MSG_CHANGE`。

    文档没说它与 `GROUP_MSG_RECEIVE` / `GROUP_MSG_REJECT` 是否都会推送（`docs/errata.md`）。

    Attributes:
        group_openid: 群的 openid。
        allow_proactive_msg: 变更后是否允许主动消息。
        previous_allow_proactive_msg: 变更前是否允许。
        op_member_openid: 操作的成员。
        bot_openid: 机器人的 openid。
        timestamp: 变更时间，Unix 秒。
    """

    event_name = "GROUP_BOT_PROACTIVE_MSG_CHANGE"
    intent = Intents.GROUP_AND_C2C_EVENT

    allow_proactive_msg: bool
    previous_allow_proactive_msg: bool | None = None


class GroupBotRecvScopeChange(_GroupBotNotice):
    """机器人在群里接收哪些消息的设置变了，对应事件 `GROUP_BOT_RECV_SCOPE_CHANGE`。

    改为 `ALL` 之后，@机器人 的消息也只推 `GROUP_MESSAGE_CREATE`（见 `GroupMessage`）。

    Attributes:
        group_openid: 群的 openid。
        recv_msg_setting: 变更后的设置。
        previous_recv_msg_setting: 变更前的设置。
        op_member_openid: 操作的成员。
        bot_openid: 机器人的 openid。
        timestamp: 变更时间，Unix 秒。
    """

    event_name = "GROUP_BOT_RECV_SCOPE_CHANGE"
    intent = Intents.GROUP_AND_C2C_EVENT

    recv_msg_setting: RecvMsgSetting
    previous_recv_msg_setting: RecvMsgSetting | None = None


class GroupBotPermissionChange(_GroupBotNotice):
    """群主或管理员修改了机器人的管理员权限，对应事件 `GROUP_BOT_PERMISSION_CHANGE`。

    一次操作改的几项在同一个事件里。

    Attributes:
        group_openid: 群的 openid。
        changes: 改了哪几项、改成了什么。
        op_member_openid: 操作的成员。
        bot_openid: 机器人的 openid。
        timestamp: 变更时间，Unix 秒。
    """

    event_name = "GROUP_BOT_PERMISSION_CHANGE"
    intent = Intents.GROUP_AND_C2C_EVENT

    changes: tuple[AdminPermissionChange, ...]


class GroupMemberRoleChange(_GroupNotice):
    """群成员的角色变了，对应事件 `GROUP_MEMBER_ROLE_CHANGE`；文档说只在机器人被设为或取消管理员时推送。

    Attributes:
        group_openid: 群的 openid。
        member_openid: 角色变了的成员，即机器人自己。
        member_role: 变更后的角色。
        previous_member_role: 变更前的角色。
        admin_permissions: 被设为管理员时，各项管理员权限是否经群主授权；平台没查到时为空。
        op_member_openid: 操作的成员。
        timestamp: 变更时间，Unix 秒。
    """

    event_name = "GROUP_MEMBER_ROLE_CHANGE"
    intent = Intents.GROUP_AND_C2C_EVENT

    member_openid: str
    member_role: GroupMemberRole
    previous_member_role: GroupMemberRole | None = None
    admin_permissions: tuple[AdminPermissionStatus, ...] = ()


# ---- 群成员 ----


class _GroupMemberNotice(Event):
    timestamp: int | None = None
    group_openid: str
    member_openid: str
    union_openid: str | None = None
    union_group_openid: str | None = None


class GroupMemberAdd(_GroupMemberNotice):
    """有新成员加入群，对应事件 `GROUP_MEMBER_ADD`。

    Attributes:
        group_openid: 群的 openid。
        member_openid: 新成员的 openid。
        timestamp: 加入时间，Unix 秒。
        union_openid: 跨应用统一的 openid；文档没有列出，实测为空串。
        union_group_openid: 跨应用统一的群 openid，机器人绑定了第三方应用时才有。
    """

    event_name = "GROUP_MEMBER_ADD"
    intent = Intents.GROUP_MEMBER_EVENT


class GroupMemberRemove(_GroupMemberNotice):
    """成员退出或被移出群，对应事件 `GROUP_MEMBER_REMOVE`。

    Attributes:
        group_openid: 群的 openid。
        member_openid: 离开的成员的 openid。
        user_openid: 他的单聊 openid，可能没有（实测没有）。
        timestamp: 离开时间，Unix 秒。
        union_openid: 跨应用统一的 openid；文档没有列出，实测为空串。
        union_group_openid: 跨应用统一的群 openid，机器人绑定了第三方应用时才有。
    """

    event_name = "GROUP_MEMBER_REMOVE"
    intent = Intents.GROUP_MEMBER_EVENT

    user_openid: str | None = None


class JoinRequestVerifyMethod(OpenStrEnum):
    """入群申请的验证方式（`JoinRequestVerifyInfo.method`）。

    Attributes:
        VERIFY_MESSAGE: 填写验证消息。
        ADMIN_REVIEW_QA: 回答问题，由管理员审核。
    """

    VERIFY_MESSAGE = "verify_message"
    ADMIN_REVIEW_QA = "admin_review_qa"


class JoinRequestSource(OpenStrEnum):
    """入群申请的来源（`GroupJoinRequest.apply_source`）。

    Attributes:
        SELF_APPLY: 主动申请。
        INVITED: 被邀请。
    """

    SELF_APPLY = "self_apply"
    INVITED = "invited"


class JoinRequestQA(Model):
    """入群申请里的一组问答。"""

    question: str = ""
    answer: str = ""


class JoinRequestVerifyInfo(Model):
    """入群申请的验证方式与申请人填写的内容。

    Attributes:
        method: 验证方式。
        verify_message: 验证消息，`method` 为 `VERIFY_MESSAGE` 时可能有。
        review_qa_list: 问答，`method` 为 `ADMIN_REVIEW_QA` 时可能有。
    """

    method: JoinRequestVerifyMethod | None = None
    verify_message: str | None = None
    review_qa_list: tuple[JoinRequestQA, ...] = ()


class JoinRequestAutoApproved(Model):
    """入群申请被自动通过时的信息。"""

    strategy_id: str | None = None


class GroupJoinRequestInfo(Model):
    """一条入群申请：申请人与申请的信息，`iter_join_requests()` 的结果；事件 `GroupJoinRequest` 继承它。

    Attributes:
        join_request_id: 申请 ID，审批时要用。
        member_openid: 申请人的 openid，审批时要用。
        union_openid: 申请人跨应用统一的 openid（如有）。
        username: 申请人昵称。
        bot: 申请人是否为机器人。
        apply_at: 申请时间，带时区。
        apply_source: 主动申请还是被邀请。
        invited_by: 邀请人的 openid，被邀请时才有。
        risk_tips: 安全提示语。
        verify_info: 验证方式与申请人填写的内容。
    """

    join_request_id: str
    member_openid: str
    union_openid: str | None = None
    username: str | None = None
    bot: bool | None = None
    apply_at: datetime | None = None
    apply_source: JoinRequestSource | None = None
    invited_by: str | None = None
    risk_tips: str | None = None
    verify_info: JoinRequestVerifyInfo | None = None


class GroupJoinRequest(GroupJoinRequestInfo, Event):
    """有人申请加群，对应事件 `GROUP_JOIN_REQUEST`。只有机器人是群管理员时才会收到。

    可以用 `approve()` / `decline()` 直接审批。申请的字段同 `GroupJoinRequestInfo`。

    Attributes:
        group_openid: 群的 openid。
        auto_approved: 已被自动通过时才有，含策略 ID。

    Example:
        ```python
        @bot.on_group_join_request
        async def review(event: pyqbot.GroupJoinRequest) -> None:
            if event.auto_approved is None:
                await event.approve()
        ```
    """

    event_name = "GROUP_JOIN_REQUEST"
    intent = Intents.GROUP_MEMBER_EVENT

    group_openid: str
    auto_approved: JoinRequestAutoApproved | None = None

    async def approve(self) -> None:
        """通过这条申请；同 `client.groups.approve_join_request()`。

        对应官方接口 `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`。

        Raises:
            APIError: 平台拒绝，例如机器人不是管理员，或申请已处理。
            NetworkError: 没有拿到平台的响应。
            RuntimeError: 事件不是 `Bot` 分发来的（没有绑定客户端），或客户端已关闭。
        """
        client = self._bound_client()
        await client.groups.approve_join_request(
            self.group_openid, self.member_openid, join_request_id=self.join_request_id
        )

    async def decline(self, *, reason: str | None = None, add_to_blacklist: bool = False) -> None:
        """拒绝这条申请；参数同 `client.groups.decline_join_request()`。

        对应官方接口 `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`。

        Raises:
            APIError: 平台拒绝，例如机器人不是管理员，或申请已处理。
            NetworkError: 没有拿到平台的响应。
            RuntimeError: 事件不是 `Bot` 分发来的（没有绑定客户端），或客户端已关闭。
        """
        client = self._bound_client()
        await client.groups.decline_join_request(
            self.group_openid,
            self.member_openid,
            join_request_id=self.join_request_id,
            reason=reason,
            add_to_blacklist=add_to_blacklist,
        )


# ---- 订阅消息 ----


class SubscribeOp(OpenIntEnum):
    """用户对订阅消息模板的操作。"""

    ACCEPT = 1
    REJECT = 2


class SubscribeResult(Model):
    """一个订阅消息模板的授权结果。

    Attributes:
        template_id: 平台提供的模板 ID。
        custom_template_id: 自定义模板 ID。
        op: 允许还是拒绝。
        subscribe_id: 订阅 ID，发送订阅消息时要用。
        subscribe_ts: 订阅时间，Unix 秒。
        update_ts: 状态最后更新时间，Unix 秒。
    """

    template_id: int | None = None
    custom_template_id: str | None = None
    op: SubscribeOp | None = None
    subscribe_id: str | None = None
    subscribe_ts: int | None = None
    update_ts: int | None = None


class SubscribeMessageStatus(Event):
    """用户或群对订阅消息模板的授权状态变了，对应事件 `SUBSCRIBE_MESSAGE_STATUS`。

    Attributes:
        openid: 用户的 openid，个人订阅时才有。
        group_openid: 群的 openid，群订阅时才有。
        result: 各模板的授权结果。
    """

    event_name = "SUBSCRIBE_MESSAGE_STATUS"
    intent = Intents.GROUP_AND_C2C_EVENT

    openid: str | None = None
    group_openid: str | None = None
    result: tuple[SubscribeResult, ...] = ()
