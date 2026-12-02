"""消息投递和已读状态。公告正文只保存一次，每个用户单独保存已读时间。"""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import and_, func, insert, literal, or_, select
from sqlalchemy.orm import Session

from app.models.mini_profile import InboxMessage, InboxRead
from app.services.mini_profile_common import beijing_now, before_cursor, encode_cursor, format_time


def stage_personal_message(
    db: Session, user_id: int, *, category: str, dedup_key: str,
    title: str, summary: str, content: str, now: datetime, target_type: str | None = None,
) -> None:
    """在调用方的事务中创建个人通知。

    业务事件只应调用一次，dedup_key 是数据库最后一道防重复约束。这里不提交，
    因而注册失败不会留下欢迎消息，领奖失败也不会产生虚假的到账通知。
    """
    db.add(InboxMessage(
        category=category, audience_type=2, recipient_user_id=user_id,
        dedup_key=dedup_key, title=title, summary=summary, content=content,
        target_type=target_type, status=1, published_at=now, created_at=now, updated_at=now,
    ))


def visible_to(user_id: int, now: datetime):
    """列表、详情和两种已读操作共用范围和有效期规则。"""
    return (
        or_(
            and_(InboxMessage.audience_type == 1, InboxMessage.recipient_user_id.is_(None)),
            and_(InboxMessage.audience_type == 2, InboxMessage.recipient_user_id == user_id),
        ),
        InboxMessage.status == 1,
        InboxMessage.published_at <= now,
        or_(InboxMessage.expires_at.is_(None), InboxMessage.expires_at > now),
    )


def unread_ids(user_id: int, now: datetime):
    receipt = select(InboxRead.message_id).where(
        InboxRead.user_id == user_id, InboxRead.message_id == InboxMessage.id,
    ).exists()
    return select(InboxMessage.id).where(*visible_to(user_id, now), ~receipt)


def unread_count(db: Session, user_id: int, now: datetime | None = None) -> int:
    return db.scalar(select(func.count()).select_from(unread_ids(user_id, now or beijing_now()).subquery())) or 0


def serialize_message(message: InboxMessage, read_at: datetime | None, *, detail: bool = False) -> dict:
    result = {
        "messageId": str(message.id), "category": message.category,
        "title": message.title, "summary": message.summary,
        "publishedAt": format_time(message.published_at), "readAt": format_time(read_at),
    }
    if detail:
        result.update(content=message.content, targetType=message.target_type, targetKey=message.target_key)
    return result


def list_messages(
    db: Session, user_id: int, limit: int, cursor: str | None, unread_only: bool, category: str | None,
) -> dict:
    now = beijing_now()
    query = select(InboxMessage, InboxRead.read_at).outerjoin(
        InboxRead, and_(InboxRead.message_id == InboxMessage.id, InboxRead.user_id == user_id),
    ).where(*visible_to(user_id, now))
    if unread_only:
        query = query.where(InboxRead.read_at.is_(None))
    if category:
        query = query.where(InboxMessage.category == category)
    query = before_cursor(query, InboxMessage.published_at, InboxMessage.id, cursor)
    rows = db.execute(query.order_by(InboxMessage.published_at.desc(), InboxMessage.id.desc()).limit(limit + 1)).all()
    next_cursor = encode_cursor(rows[limit - 1][0].published_at, rows[limit - 1][0].id) if len(rows) > limit else None
    return {
        "items": [serialize_message(message, read_at) for message, read_at in rows[:limit]],
        "nextCursor": next_cursor, "unreadCount": unread_count(db, user_id, now),
    }


def get_message(db: Session, user_id: int, message_id: int, now: datetime) -> InboxMessage:
    message = db.scalar(select(InboxMessage).where(InboxMessage.id == message_id, *visible_to(user_id, now)))
    if message is None:
        raise HTTPException(404, "消息不存在或已下线")
    return message


def mark_read(db: Session, user_id: int, message_id: int) -> dict:
    """单条和全部已读入口会先锁住当前用户，重试始终返回第一次写入的时间。"""
    now = beijing_now()
    get_message(db, user_id, message_id, now)
    receipt = db.get(InboxRead, (user_id, message_id))
    if receipt is None:
        # 与数据库 DATETIME(3) 保持一致，首次接口响应与随后查询得到相同精度。
        read_at = now.replace(microsecond=(now.microsecond // 1000) * 1000)
        receipt = InboxRead(user_id=user_id, message_id=message_id, read_at=read_at)
        db.add(receipt)
    db.commit()
    return {"readAt": format_time(receipt.read_at), "unreadCount": unread_count(db, user_id)}


def mark_all_read(db: Session, user_id: int) -> dict:
    """在数据库内按当时的收件范围批量写入，避免把全部消息 ID 拉到进程中。

    只选取缺少回执的消息。已存在的回执不会被覆盖，同用户的单条操作也会
    通过用户行锁排队，联合主键负责兜底。
    """
    now = beijing_now()
    read_at = now.replace(microsecond=(now.microsecond // 1000) * 1000)
    # MySQL 5.7 允许 INSERT ... SELECT 直接连接目标表，避免在子查询里读取目标表。
    pending = select(literal(user_id), InboxMessage.id, literal(read_at)).select_from(InboxMessage).outerjoin(
        InboxRead, and_(InboxRead.message_id == InboxMessage.id, InboxRead.user_id == user_id),
    ).where(*visible_to(user_id, now), InboxRead.message_id.is_(None))
    result = db.execute(insert(InboxRead).from_select(["user_id", "message_id", "read_at"], pending))
    db.commit()
    return {"updatedCount": result.rowcount, "unreadCount": unread_count(db, user_id)}
