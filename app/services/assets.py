"""用户成长值、划水币和每日签到。余额与流水由同一个写事务结算。"""

import json
from calendar import monthrange
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mini_profile import AssetLog, UserAsset, UserCheckin
from app.services.mini_profile_common import beijing_now, before_cursor, encode_cursor, format_time
from app.services.system_config import get_config_value

LEVEL_DEFAULTS = [
    {"level": 1, "name": "青铜划水员", "minXp": 0},
    {"level": 2, "name": "白银划水员", "minXp": 100},
    {"level": 3, "name": "黄金划水员", "minXp": 500},
    {"level": 4, "name": "铂金划水员", "minXp": 3000},
]
CHECKIN_DEFAULTS = {"coins": 5, "xp": 20}


def read_json_config(db: Session, key: str, default):
    """配置值存 JSON。未启用或未设置时使用模块默认值，已启用的错误配置提示运维修正。"""
    raw = get_config_value(db, key)
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        raise HTTPException(503, f"{key} 配置格式错误") from None


def growth(db: Session, total_xp: int) -> dict:
    levels = read_json_config(db, "WX_LEVEL_RULES", LEVEL_DEFAULTS)
    if not isinstance(levels, list) or not levels:
        raise HTTPException(503, "WX_LEVEL_RULES 至少需要一个等级")
    previous_xp = -1
    for number, rule in enumerate(levels, 1):
        if (
            not isinstance(rule, dict) or type(rule.get("level")) is not int or rule["level"] != number
            or not isinstance(rule.get("name"), str) or not rule["name"].strip()
            or type(rule.get("minXp")) is not int or rule["minXp"] <= previous_xp
            or (number == 1 and rule["minXp"] != 0)
        ):
            raise HTTPException(503, "WX_LEVEL_RULES 的等级或成长值门槛无效")
        previous_xp = rule["minXp"]
    # 门槛使用累计 XP，领取成长值时无需额外维护一个易失同步的等级字段。
    next_index = next((i for i, rule in enumerate(levels) if rule["minXp"] > total_xp), len(levels))
    current = levels[next_index - 1]
    following = levels[next_index] if next_index < len(levels) else None
    return {
        "level": current["level"], "levelName": current["name"], "totalXp": total_xp,
        "nextLevel": following["level"] if following else None,
        "nextLevelName": following["name"] if following else None,
        "nextLevelXp": following["minXp"] if following else None,
        "xpToNextLevel": following["minXp"] - total_xp if following else 0,
    }


def checkin_reward(db: Session) -> dict:
    reward = read_json_config(db, "WX_CHECKIN_REWARD", CHECKIN_DEFAULTS)
    if not isinstance(reward, dict) or any(
        type(reward.get(key)) is not int or not 0 <= reward[key] <= 2**32 - 1 for key in ("coins", "xp")
    ):
        raise HTTPException(503, "WX_CHECKIN_REWARD 需要非负整数 coins 和 xp")
    return {"coins": reward["coins"], "xp": reward["xp"]}


def credit_asset(
    db: Session, user_id: int, *, coins: int, xp: int,
    source_type: str, source_id: int, description: str, now: datetime,
) -> UserAsset:
    """增加余额与成长值，同时登记一条流水。

    调用者已持有用户行锁，负责检查来源是否已经结算并提交事务。流水唯一键
    (user_id, source_type, source_id) 再为重复来源兜底，冲突会使整笔事务回滚。
    扩展新奖励时使用稳定来源编号，并与对应的业务记录在同一次提交中完成。
    """
    asset = db.get(UserAsset, user_id)
    if asset is None:
        asset = UserAsset(user_id=user_id, coin_balance=0, total_xp=0, created_at=now, updated_at=now)
        db.add(asset)
        db.flush()  # 流水外键指向账户，首次发奖先建立账户。
    asset.coin_balance += coins
    asset.total_xp += xp
    asset.updated_at = now
    db.add(AssetLog(
        user_id=user_id, coin_delta=coins, xp_delta=xp, coin_balance_after=asset.coin_balance,
        total_xp_after=asset.total_xp, source_type=source_type, source_id=source_id,
        description=description, created_at=now,
    ))
    return asset


def wallet(db: Session, user_id: int, limit: int, cursor: str | None) -> dict:
    query = before_cursor(select(AssetLog).where(AssetLog.user_id == user_id), AssetLog.created_at, AssetLog.id, cursor)
    rows = db.scalars(query.order_by(AssetLog.created_at.desc(), AssetLog.id.desc()).limit(limit + 1)).all()
    asset = db.get(UserAsset, user_id)
    return {
        "balance": asset.coin_balance if asset else 0,
        "items": [{
            "id": str(row.id), "coinDelta": row.coin_delta, "xpDelta": row.xp_delta,
            "balanceAfter": row.coin_balance_after, "sourceType": row.source_type,
            "description": row.description, "createdAt": format_time(row.created_at),
        } for row in rows[:limit]],
        "nextCursor": encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None,
    }


def checkin_status(db: Session, user_id: int, today: date) -> dict:
    yesterday = today - timedelta(days=1)
    latest = db.scalar(select(UserCheckin).where(
        UserCheckin.user_id == user_id, UserCheckin.checkin_date.between(yesterday, today),
    ).order_by(UserCheckin.checkin_date.desc()).limit(1))
    return {
        "today": today.isoformat(), "checkedInToday": latest is not None and latest.checkin_date == today,
        "streakDays": latest.streak_days if latest else 0,
    }


def checkin_calendar(db: Session, user_id: int, month: str | None) -> dict:
    today = beijing_now().date()
    month = month if month is not None else today.strftime("%Y-%m")
    try:
        first = date.fromisoformat(f"{month}-01")
        last = first.replace(day=monthrange(first.year, first.month)[1])
    except ValueError:
        raise HTTPException(422, "月份应为 YYYY-MM") from None
    dates = db.scalars(select(UserCheckin.checkin_date).where(
        UserCheckin.user_id == user_id, UserCheckin.checkin_date.between(first, last),
    ).order_by(UserCheckin.checkin_date)).all()
    return {
        **checkin_status(db, user_id, today), "month": month,
        "dates": [day.isoformat() for day in dates], "reward": checkin_reward(db),
    }


def check_in(db: Session, user_id: int) -> dict:
    """在用户行锁内处理北京时间的今日签到。重试返回当日原始奖励和当前余额。"""
    now = beijing_now().replace(microsecond=0)
    today = now.date()
    record = db.scalar(select(UserCheckin).where(UserCheckin.user_id == user_id, UserCheckin.checkin_date == today))
    already_checked_in = record is not None
    if record is None:
        reward = checkin_reward(db)
        yesterday = today - timedelta(days=1)
        previous = db.scalar(select(UserCheckin).where(
            UserCheckin.user_id == user_id, UserCheckin.checkin_date == yesterday,
        ))
        record = UserCheckin(
            user_id=user_id, checkin_date=today, streak_days=previous.streak_days + 1 if previous else 1,
            checked_in_at=now,
        )
        db.add(record)
        db.flush()
        asset = credit_asset(
            db, user_id, coins=reward["coins"], xp=reward["xp"], source_type="checkin",
            source_id=record.id, description="每日签到", now=now,
        )
    else:
        ledger = db.scalar(select(AssetLog).where(
            AssetLog.user_id == user_id, AssetLog.source_type == "checkin", AssetLog.source_id == record.id,
        ))
        if ledger is None:
            raise HTTPException(409, "签到记录缺少结算流水，请联系运营核查")
        reward = {"coins": ledger.coin_delta, "xp": ledger.xp_delta}
        asset = db.get(UserAsset, user_id)
    db.commit()
    return {
        "date": today.isoformat(), "checkedInAt": format_time(record.checked_in_at),
        "alreadyCheckedIn": already_checked_in, "streakDays": record.streak_days,
        "reward": reward, "balance": asset.coin_balance, "totalXp": asset.total_xp,
    }
