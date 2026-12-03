"""管理员调账。与签到、任务奖励等操作共用钱包和用户行锁。"""

from hashlib import blake2b

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.mini_profile import AssetLog, UserAsset
from app.models.mini_user import WxMiniUser
from app.services.assets import credit_asset
from app.services.mini_profile_common import beijing_now

_SOURCE_TYPE = "admin_adjustment"
_MAX_BALANCE = 2**64 - 1
_SEARCH_LIMIT = 20


def find_users(db: Session, keyword: str) -> dict:
    """昵称支持部分匹配。数字输入会把精确匹配的用户 ID 排在前面。"""
    nickname_match = WxMiniUser.nickname.contains(keyword, autoescape=True)
    query = select(WxMiniUser.id, WxMiniUser.nickname, UserAsset.coin_balance).outerjoin(
        UserAsset, UserAsset.user_id == WxMiniUser.id,
    ).where(WxMiniUser.status == 1)
    if keyword.isascii() and keyword.isdecimal() and 0 < int(keyword) <= _MAX_BALANCE:
        id_match = WxMiniUser.id == int(keyword)
        query = query.where(or_(id_match, nickname_match)).order_by(id_match.desc())
    else:
        query = query.where(nickname_match)

    rows = list(db.execute(query.order_by(WxMiniUser.id).limit(_SEARCH_LIMIT + 1)))
    return {
        "items": [{"id": str(row.id), "nickname": row.nickname, "balance": str(row.coin_balance or 0)}
                  for row in rows[:_SEARCH_LIMIT]],
        "hasMore": len(rows) > _SEARCH_LIMIT,
    }


def adjust_wallet(
    db: Session, admin_id: int, user_id: int, request_id: str, delta: int, reason: str,
) -> dict:
    """按 ID 升序锁住操作人和目标账号，在锁内重新检查权限与余额。"""
    if user_id > _MAX_BALANCE:
        raise HTTPException(404, "用户不存在或不可用")
    if delta == 0:
        raise HTTPException(422, "调整数量须为非零整数")

    # 登录查询可能建立了旧快照。先结束只读事务，再以固定顺序取锁，避免管理员互相调账时交叉持锁。
    db.rollback()
    identities = {}
    for account_id in sorted({admin_id, user_id}):
        identities[account_id] = db.execute(select(WxMiniUser.status, WxMiniUser.is_admin).where(
            WxMiniUser.id == account_id,
        ).with_for_update()).one_or_none()
    admin = identities[admin_id]
    if admin is None or admin.status != 1 or admin.is_admin != 1:
        raise HTTPException(403, "需要管理员权限")

    # 复用已有流水唯一键。客户端在超时后使用原编号，重复提交只返回首次结果。
    identity = f"{admin_id}:{request_id}"
    source_id = int.from_bytes(blake2b(identity.encode("ascii"), digest_size=8).digest(), "big") >> 1
    description = f"管理员调整划水币（管理员 ID {admin_id}）"
    if reason:
        description += f"：{reason}"
    previous = db.scalar(select(AssetLog).where(
        AssetLog.user_id == user_id, AssetLog.source_type == _SOURCE_TYPE, AssetLog.source_id == source_id,
    ))
    if previous is not None:
        if previous.coin_delta != delta or previous.description != description:
            raise HTTPException(409, "该请求编号已用于另一笔调整")
        return {"userId": str(user_id), "delta": delta, "balance": str(previous.coin_balance_after)}

    target = identities[user_id]
    if target is None or target.status != 1:
        raise HTTPException(404, "用户不存在或不可用")
    asset = db.get(UserAsset, user_id)
    balance = (asset.coin_balance if asset else 0) + delta
    if balance < 0:
        raise HTTPException(409, "余额不足，无法扣减")
    if balance > _MAX_BALANCE:
        raise HTTPException(409, "调整后超出账户余额范围")

    credit_asset(
        db, user_id, coins=delta, xp=0, source_type=_SOURCE_TYPE, source_id=source_id,
        description=description, now=beijing_now().replace(microsecond=0),
    )
    db.commit()
    return {"userId": str(user_id), "delta": delta, "balance": str(balance)}
