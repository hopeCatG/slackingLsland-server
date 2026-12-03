"""按游戏计算复活效果，统一结算划水币余额和流水。"""

from hashlib import blake2b
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.games import GameCatalog, GameScoreRecord
from app.models.mini_profile import AssetLog, UserAsset
from app.schemas.games import DollRevivalRequest, GameRevivalRequest
from app.services.assets import credit_asset
from app.services.games import get_game
from app.services.mini_profile_common import beijing_now, begin_user_write

_SOURCE_TYPE = "game_revival"
_BOARD_SIZE = 4
_DOLL_WARNING_TOP = 114_000  # 与 H5 的 WARNING_Y 保持一致，坐标单位为千分之一。


def _revival_cost(game: GameCatalog) -> int | None:
    # 未配置、零和负数均表示不开启复活。
    return game.revival if game.code in ("2048", "doll_merge") and game.revival is not None and game.revival > 0 else None


def get_quote(db: Session, code: str, user_id: int) -> dict:
    cost = _revival_cost(get_game(db, code))
    asset = db.get(UserAsset, user_id)
    balance = asset.coin_balance if asset else 0
    # 余额是 BIGINT，使用字符串精确展示。能否支付也直接由服务端判断。
    return {"cost": cost, "balance": str(balance), "canAfford": cost is not None and balance >= cost}


def _revived_board(board: list[int]) -> list[int]:
    """只接受满格且无法合并的终盘，按数值、从左到右从上到下的顺序移除两块。"""
    for i, tile in enumerate(board):
        if (
            tile & (tile - 1)
            or (i % _BOARD_SIZE < _BOARD_SIZE - 1 and tile == board[i + 1])
            or (i < len(board) - _BOARD_SIZE and tile == board[i + _BOARD_SIZE])
        ):
            raise HTTPException(422, "棋盘仍可继续移动或包含无效方块")

    revived = board.copy()
    # Python 排序稳定，相同数值沿用棋盘顺序，每次重试都会返回相同的两处空格。
    for i in sorted(range(len(board)), key=board.__getitem__)[:2]:
        revived[i] = 0
    return revived


def revive(
    db: Session, code: str, user_id: int, run_id: UUID, payload: GameRevivalRequest | DollRevivalRequest,
) -> dict:
    """在用户行锁内复用钱包流水的唯一来源键。一次扣费同时写入余额和流水。"""
    begin_user_write(db, user_id)
    game = get_game(db, code)
    if game.code == "2048" and isinstance(payload, GameRevivalRequest):
        effect = {"board": _revived_board(payload.board)}
        # 沿用已有的 2048 流水来源编号。
        identity = f"{game.id}:{run_id}:{payload.moveCount}:{','.join(map(str, payload.board))}"
    elif game.code == "doll_merge" and isinstance(payload, DollRevivalRequest):
        if len({piece.id for piece in payload.pieces}) != len(payload.pieces):
            raise HTTPException(422, "娃娃编号有重复")
        highest = sorted(payload.pieces, key=lambda piece: (piece.top, piece.id))[:2]
        if highest[0].top > _DOLL_WARNING_TOP:
            raise HTTPException(422, "娃娃还未达到警戒线")
        effect = {"removedIds": [piece.id for piece in highest]}
        # 按编号规范化终盘。相同终盘重试时返回相同的移除列表和扣费结果。
        snapshot = ",".join(f"{piece.id}/{piece.level}/{piece.top}" for piece in sorted(payload.pieces, key=lambda p: p.id))
        identity = f"{game.id}:{run_id}:{payload.dropCount}:{snapshot}"
    else:
        raise HTTPException(422, "该复活数据与游戏玩法不匹配")

    # 价格只用于确认，改价后重试仍识别已入账的请求。
    source_id = int.from_bytes(blake2b(identity.encode("ascii"), digest_size=8).digest(), "big") >> 1
    previous = db.scalar(select(AssetLog).where(
        AssetLog.user_id == user_id, AssetLog.source_type == _SOURCE_TYPE, AssetLog.source_id == source_id,
    ))
    if previous is not None:
        return {**effect, "cost": -previous.coin_delta, "balance": str(previous.coin_balance_after)}

    finished = db.scalar(select(GameScoreRecord.id).where(
        GameScoreRecord.user_id == user_id, GameScoreRecord.game_id == game.id, GameScoreRecord.run_id == str(run_id),
    ))
    if finished is not None:
        raise HTTPException(409, "本局已经结算")

    cost = _revival_cost(game)
    if cost is None or cost != payload.expectedCost:
        raise HTTPException(409, "复活费用已更新，请重新确认")
    asset = db.get(UserAsset, user_id)
    if asset is None or asset.coin_balance < cost:
        raise HTTPException(409, "划水币余额不足")

    wallet = credit_asset(
        db, user_id, coins=-cost, xp=0, source_type=_SOURCE_TYPE, source_id=source_id,
        description=f"游戏：{game.name} 复活", now=beijing_now().replace(microsecond=0),
    )
    balance = str(wallet.coin_balance)
    db.commit()
    return {**effect, "cost": cost, "balance": balance}
