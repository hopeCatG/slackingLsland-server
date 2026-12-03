"""小程序登录态与游戏会话之间的边界。"""

import hashlib
from datetime import timedelta
from secrets import token_urlsafe

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.games import GameWebTicket
from app.models.mini_user import WxMiniUser
from app.services.mini_profile_common import beijing_now
from app.services.wechat_auth import create_access_token, get_token_user_id

_TICKET_TTL_SECONDS = 90
_SESSION_TTL_SECONDS = 8 * 60 * 60
_GAME_SCOPE = "games"


def issue_game_session(user_id: int) -> dict:
    """仅为已经通过鉴权的用户签发游戏专用令牌。"""
    access_token = create_access_token(user_id, scope=_GAME_SCOPE, ttl_seconds=_SESSION_TTL_SECONDS)
    return {"accessToken": access_token, "userId": str(user_id), "expiresIn": _SESSION_TTL_SECONDS}


def issue_web_ticket(db: Session, user_id: int) -> dict:
    """将已认证的小程序账号换成适合放在 WebView URL 的短效票据。"""
    token = token_urlsafe(32)
    now = beijing_now().replace(microsecond=0)
    db.add(GameWebTicket(
        token_hash=hashlib.sha256(token.encode("ascii")).digest(),
        user_id=user_id,
        created_at=now,
        expires_at=now + timedelta(seconds=_TICKET_TTL_SECONDS),
    ))
    db.commit()
    return {"token": token, "expiresIn": _TICKET_TTL_SECONDS}


def exchange_web_ticket(db: Session, token: str) -> dict:
    """带条件 UPDATE 核销票据。同一票据的并发请求最多有一个更新成功。"""
    token_hash = hashlib.sha256(token.encode("ascii")).digest()
    now = beijing_now().replace(microsecond=0)
    redeemed = db.execute(
        update(GameWebTicket)
        .where(
            GameWebTicket.token_hash == token_hash,
            GameWebTicket.used_at.is_(None),
            GameWebTicket.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if redeemed.rowcount != 1:
        raise HTTPException(401, "游戏入口已失效，请返回小程序重新打开")

    ticket = db.get(GameWebTicket, token_hash)
    user = db.get(WxMiniUser, ticket.user_id) if ticket else None
    if user is None or user.status != 1:
        db.commit()
        raise HTTPException(401, "小程序账号已失效，请重新登录")

    session = issue_game_session(user.id)
    db.commit()
    return session


def optional_game_user(db: Session, authorization: str | None) -> int | None:
    """未登录可浏览官方主题。带了会话令牌时，必须验证签名、用途和用户状态。"""
    if authorization is None:
        return None
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "游戏登录已失效，请从小程序重新打开")

    user_id = get_token_user_id(authorization[7:].strip(), scope=_GAME_SCOPE)
    user = db.get(WxMiniUser, user_id)
    if user is None or user.status != 1:
        raise HTTPException(401, "游戏登录已失效，请从小程序重新打开")
    return user_id
