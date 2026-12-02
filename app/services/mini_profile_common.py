"""个人中心约定的业务时钟、分页及用户写事务入口。"""

import json
from base64 import urlsafe_b64decode, urlsafe_b64encode
from binascii import Error as Base64Error
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.mini_user import WxMiniUser

BEIJING = timezone(timedelta(hours=8))


def beijing_now() -> datetime:
    """新业务表的 DATETIME 统一写北京时间，消除应用和数据库时区差异。"""
    return datetime.now(BEIJING).replace(tzinfo=None)


def format_time(value: datetime | None) -> str | None:
    return value.replace(tzinfo=BEIJING).isoformat() if value is not None else None


def begin_user_write(db: Session, user_id: int) -> None:
    """在写请求最前面使用。锁住已有用户行，也能保护尚未创建的余额或进度行。

    认证查用户时，MySQL 可能已建立旧的 REPEATABLE READ 快照。这里结束该
    只读事务，获取用户行锁，再读取业务数据，才能看见同用户上一笔已提交的
    写入。调用方负责一次性提交，且调用前不得暂存任何要提交的数据。
    """
    db.rollback()
    status = db.scalar(select(WxMiniUser.status).where(WxMiniUser.id == user_id).with_for_update())
    if status != 1:
        raise HTTPException(401, "登录已失效，请重新登录")


def encode_cursor(timestamp: datetime, row_id: int) -> str:
    payload = json.dumps([timestamp.isoformat(), row_id]).encode("ascii")
    return urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def before_cursor(query, timestamp_column, id_column, cursor: str | None):
    """按时间和主键倒序；同一秒有多条记录时，仍能稳定向后分页。"""
    if cursor is None:
        return query
    try:
        timestamp, row_id = json.loads(urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        timestamp = datetime.fromisoformat(timestamp)
        if timestamp.tzinfo or type(row_id) is not int or not 0 < row_id < 2**64:
            raise ValueError("invalid cursor")
    except (ValueError, TypeError, Base64Error):
        raise HTTPException(422, "无效的分页游标") from None
    return query.where(or_(
        timestamp_column < timestamp,
        and_(timestamp_column == timestamp, id_column < row_id),
    ))
