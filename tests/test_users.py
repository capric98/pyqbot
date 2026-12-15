"""单聊用户的信息。"""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx2
import pytest

import pyqbot

APP_SECRET = "secret-value-never-shown"
# token 不能是 APP_SECRET 的子串，否则脱敏 token 时会顺带破坏 APP_SECRET，掩盖它没被脱敏。
TOKEN = "TOKEN-9F3A"
OPENID = "CADF012424CB537DDBC9950A90732538"


class Platform:
    def __init__(self, response: httpx2.Response) -> None:
        self.requests: list[tuple[str, str, object]] = []
        self.response = response

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/app/getAppAccessToken":
            return httpx2.Response(200, json={"access_token": TOKEN, "expires_in": "7200"})
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, request.url.raw_path.decode(), body))
        return self.response


@asynccontextmanager
async def client_for(platform: Platform) -> AsyncGenerator[pyqbot.Client]:
    async with (
        httpx2.AsyncClient(transport=httpx2.MockTransport(platform.handle)) as http_client,
        pyqbot.Client("app-id", APP_SECRET, http_client=http_client) as client,
    ):
        yield client


async def test_get_user_decodes_the_documented_example() -> None:
    # 接口页「用户开启了主动消息返回」的示例，另加字段表里有、示例里没有的 union_openid。
    example = {
        "username": "笑😊心❤️",
        "allow_proactive_msg": True,
        "avatar": "https://thirdqq.qlogo.cn/bqqthird?key=AwviarjcoNVX&kti=avZwqQAAAAI&s=640",
        "union_openid": "U_9F3A",
    }
    platform = Platform(httpx2.Response(200, json=example))

    async with client_for(platform) as client:
        info = await client.users.get(OPENID)

    assert info == pyqbot.UserInfo(
        username="笑😊心❤️",
        allow_proactive_msg=True,
        avatar="https://thirdqq.qlogo.cn/bqqthird?key=AwviarjcoNVX&kti=avZwqQAAAAI&s=640",
        union_openid="U_9F3A",
    )
    assert platform.requests == [("GET", f"/v2/users/{OPENID}/info", None)]


async def test_get_user_tolerates_missing_and_malformed_fields() -> None:
    platform = Platform(httpx2.Response(200, json={"allow_proactive_msg": "yes", "extra": 1}))

    async with client_for(platform) as client:
        info = await client.users.get(OPENID)

    assert info == pyqbot.UserInfo()


async def test_get_user_who_is_not_a_friend_raises_the_platform_error() -> None:
    message = f"无好友关系 {APP_SECRET} {TOKEN}"
    body = {"code": 40184001, "err_code": 40184001, "message": message}
    platform = Platform(httpx2.Response(400, json=body))

    async with client_for(platform) as client:
        with pytest.raises(pyqbot.APIError) as caught:
            await client.users.get(OPENID)

    assert caught.value.err_code == 40184001
    assert APP_SECRET not in str(caught.value)
    assert TOKEN not in str(caught.value)
    assert "无好友关系" in str(caught.value)


async def test_get_user_escapes_the_openid_and_rejects_an_empty_one() -> None:
    platform = Platform(httpx2.Response(200, json={}))

    async with client_for(platform) as client:
        await client.users.get("a/b")
        with pytest.raises(ValueError, match="user_openid"):
            await client.users.get("")

    assert platform.requests == [("GET", "/v2/users/a%2Fb/info", None)]
