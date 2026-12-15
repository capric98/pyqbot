"""单聊用户的信息（`autogen/api/v2_users_user_openid_info.get.md`）。"""

from .._model import Model


class UserInfo(Model):
    """用户的基本信息，由 `client.users.get()` 返回。

    Attributes:
        username: 昵称。
        avatar: 头像原图的地址。
        allow_proactive_msg: 用户是否接收主动消息；为假时主动消息会被拒。
        union_openid: 跨应用统一的 openid，机器人绑定了第三方应用时才有。
    """

    username: str | None = None
    avatar: str | None = None
    allow_proactive_msg: bool | None = None
    union_openid: str | None = None
