"""个人中心与二级页面接口。私有资源一律从 Bearer 身份取得用户 ID。"""

import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.users import get_current_user
from app.core.response import success_response
from app.database import get_db
from app.models.mini_profile import UserAsset, UserFavorite, UserFeedback
from app.models.mini_user import WxMiniUser
from app.services.assets import check_in, checkin_calendar, checkin_status, growth, read_json_config, wallet
from app.services.inbox import unread_count
from app.services.mini_profile_common import beijing_now, before_cursor, begin_user_write, encode_cursor, format_time
from app.services.user_tasks import TOOL_FAVORITED, claim_task, list_tasks, record_task_event

router = APIRouter(tags=["小程序个人中心"])

# 收藏工具由服务端固定登记，避免客户端任意写入工具键或提供跳转地址。
# 现有小程序版本可见性继续由页面控制，新增工具时也在这里登记同一个 toolKey。
TOOLS = {
    "personality": {"title": "人格测试", "route": "/pages/test/index", "icon": "/static/home/feature-1.png"},
    "answer_book": {"title": "答案之书", "route": "/pages/answer-book/index", "icon": "/static/home/feature-6.png"},
    "chat_companion": {"title": "聊天搭子", "route": "/pages/chat-companion/index", "icon": "/static/home/feature-3.png"},
}


class FeedbackPayload(BaseModel):
    category: Literal["problem", "suggestion", "other"]
    content: str = Field(min_length=1, max_length=2000)
    contact: str | None = Field(default=None, max_length=128)


@router.get("/users/me/overview", summary="获取个人中心首页数据")
def overview(db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    """一次请求加载个人中心。老用户未获得过奖励时，账户以零值展示。"""
    now = beijing_now()
    asset = db.get(UserAsset, user.id)
    favorites = db.scalar(select(func.count()).select_from(UserFavorite).where(UserFavorite.user_id == user.id)) or 0
    tasks = list_tasks(db, user.id, now)
    return success_response(data={
        "user": {"id": user.id, "nickname": user.nickname, "avatarUrl": user.avatar_url, "is_admin": user.is_admin == 1},
        "growth": growth(db, asset.total_xp if asset else 0),
        "favoriteCount": favorites, "coinBalance": asset.coin_balance if asset else 0,
        "unreadCount": unread_count(db, user.id, now),
        "checkin": checkin_status(db, user.id, now.date()),
        "claimableTaskCount": sum(task["status"] == "claimable" for task in tasks),
    })


@router.get("/favorites", summary="获取我的工具收藏")
def get_favorites(
    cursor: str | None = Query(None, max_length=160), limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    query = before_cursor(
        select(UserFavorite).where(UserFavorite.user_id == user.id), UserFavorite.created_at, UserFavorite.id, cursor,
    )
    rows = db.scalars(query.order_by(UserFavorite.created_at.desc(), UserFavorite.id.desc()).limit(limit + 1)).all()
    return success_response(data={
        "items": [{
            "toolKey": row.tool_key, "createdAt": format_time(row.created_at), **TOOLS.get(row.tool_key, {}),
        } for row in rows[:limit]],
        "nextCursor": encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None,
    })


@router.put("/favorites/tools/{tool_key}", summary="收藏一个工具")
def put_favorite(tool_key: str, db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    if tool_key not in TOOLS:
        raise HTTPException(404, "工具不存在")
    user_id = user.id
    begin_user_write(db, user_id)
    row = db.scalar(select(UserFavorite).where(UserFavorite.user_id == user_id, UserFavorite.tool_key == tool_key))
    if row is None:
        now = beijing_now().replace(microsecond=0)
        row = UserFavorite(user_id=user_id, tool_key=tool_key, created_at=now)
        db.add(row)
        # 收藏与首次收藏任务同时落库。已经收藏时只返回记录，不再次增加任务进度。
        record_task_event(db, user_id, TOOL_FAVORITED, now)
    db.commit()
    return success_response(data={"toolKey": tool_key, "favorited": True, "createdAt": format_time(row.created_at)})


@router.delete("/favorites/tools/{tool_key}", summary="取消收藏工具")
def delete_favorite(tool_key: str, db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    user_id = user.id
    begin_user_write(db, user_id)
    row = db.scalar(select(UserFavorite).where(UserFavorite.user_id == user_id, UserFavorite.tool_key == tool_key))
    if row is not None:
        db.delete(row)
    db.commit()
    return success_response(data={"toolKey": tool_key, "favorited": False})


@router.get("/wallet", summary="获取划水币余额与流水")
def get_wallet(
    cursor: str | None = Query(None, max_length=160), limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    return success_response(data=wallet(db, user.id, limit, cursor))


@router.get("/checkins", summary="获取签到日历及今日状态")
def get_checkins(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    return success_response(data=checkin_calendar(db, user.id, month))


@router.post("/checkins", summary="完成今日签到")
def post_checkin(db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    user_id = user.id
    begin_user_write(db, user_id)
    return success_response(data=check_in(db, user_id))


@router.get("/tasks", summary="获取任务和领取状态")
def get_tasks(db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    return success_response(data={"items": list_tasks(db, user.id, beijing_now())})


@router.post("/tasks/{task_key}/claim", summary="领取任务奖励")
def post_claim(
    task_key: str, cycle_key: str | None = Query(None, max_length=16),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    user_id = user.id
    begin_user_write(db, user_id)
    return success_response(data=claim_task(db, user_id, task_key, cycle_key))


@router.get("/help/faq", summary="获取小程序常见问题")
def get_faq(db: Session = Depends(get_db)) -> dict:
    faq = read_json_config(db, "WX_HELP_FAQ", [])
    if not isinstance(faq, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("question"), str)
        or not isinstance(item.get("answer"), str) for item in faq
    ):
        raise HTTPException(503, "WX_HELP_FAQ 需要包含 question 和 answer 的数组")
    return success_response(data={
        "items": [{"question": item["question"], "answer": item["answer"]} for item in faq],
    })


@router.post("/feedback", summary="提交问题反馈")
def post_feedback(
    payload: FeedbackPayload, db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    content = payload.content.strip()
    if not content:
        raise HTTPException(422, "请填写反馈内容")
    now = beijing_now().replace(microsecond=0)
    feedback = UserFeedback(
        feedback_no=secrets.token_hex(13), user_id=user.id, category=payload.category, content=content,
        contact=(payload.contact or "").strip() or None, status=0, created_at=now, updated_at=now,
    )
    db.add(feedback)
    db.commit()
    return success_response(data={"feedbackNo": feedback.feedback_no, "createdAt": format_time(now)})
