"""游戏目录、主题和成绩。新的 H5 游戏可以复用数据库与 API 外层。"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.games import GameAsset, GameCatalog, GameScoreRecord, GameTheme
from app.schemas.games import GameScoreRequest, GameThemeRequest
from app.services.game_assets import get_game_asset_urls
from app.services.mini_profile_common import beijing_now, before_cursor, begin_user_write, encode_cursor, format_time

# 与 h5-games 的 2048 主题编辑器、规则版本一同维护。更高等级仍可用数字显示。
_2048_TILE_KEYS = frozenset(str(2**rank) for rank in range(1, 14))
_DOLL_LEVEL_COUNT = 10
_THEME_KEYS = {"2048": _2048_TILE_KEYS, "doll_merge": frozenset(str(level) for level in range(1, _DOLL_LEVEL_COUNT + 1))}


def list_games(db: Session) -> list[dict]:
    games = db.scalars(select(GameCatalog).where(GameCatalog.is_enabled == 1).order_by(GameCatalog.sort, GameCatalog.id))
    return [{"code": game.code, "name": game.name, "coverUrl": game.cover_url} for game in games]


def get_game(db: Session, code: str) -> GameCatalog:
    game = db.scalar(select(GameCatalog).where(GameCatalog.code == code, GameCatalog.is_enabled == 1))
    if game is None:
        raise HTTPException(404, "该游戏暂不可用")
    return game


def _theme_tiles(theme: GameTheme) -> dict[str, int]:
    """兼容历史配置，忽略不可用的素材值，让方块正常回退到数字。"""
    config = theme.config_json if isinstance(theme.config_json, dict) else {}
    tiles = config.get("tiles")
    if not isinstance(tiles, dict):
        return {}
    return {
        tile: asset_id for tile, asset_id in tiles.items()
        if type(asset_id) is int and 0 < asset_id < 2**64
    }


def _serialize_themes(db: Session, themes: list[GameTheme]) -> list[dict]:
    # 一次查齐素材后再次检查归属，防止数据库里残留错误引用时暴露其他账号的图片。
    mappings = [_theme_tiles(theme) for theme in themes]
    asset_ids = {asset_id for tiles in mappings for asset_id in tiles.values()}
    assets = {asset.id: asset for asset in db.scalars(select(GameAsset).where(GameAsset.id.in_(asset_ids)))} if asset_ids else {}
    allowed_mappings = [
        {
            tile: asset_id for tile, asset_id in tiles.items()
            if asset_id in assets and assets[asset_id].owner_user_id in (None, theme.owner_user_id)
        }
        for theme, tiles in zip(themes, mappings)
    ]
    allowed_ids = {asset_id for tiles in allowed_mappings for asset_id in tiles.values()}
    urls = get_game_asset_urls(db, [assets[asset_id] for asset_id in allowed_ids])

    return [
        {
            "id": str(theme.id),
            "code": theme.code,
            "name": theme.name,
            "official": theme.owner_user_id is None,
            "tiles": {tile: {"id": str(asset_id), "url": urls[asset_id]} for tile, asset_id in tiles.items()},
        }
        for theme, tiles in zip(themes, allowed_mappings)
    ]


def list_themes(db: Session, game: GameCatalog, user_id: int | None) -> list[dict]:
    owner = GameTheme.owner_user_id
    visible = owner.is_(None) if user_id is None else or_(owner.is_(None), owner == user_id)
    themes = db.scalars(
        select(GameTheme).where(GameTheme.game_id == game.id, GameTheme.is_enabled == 1, visible)
        .order_by(GameTheme.sort, GameTheme.id)
    ).all()
    return _serialize_themes(db, list(themes))


def _owned_theme(db: Session, game_id: int, user_id: int, theme_id: str) -> GameTheme:
    if int(theme_id) >= 2**64:
        raise HTTPException(404, "自定义主题不存在")
    theme = db.scalar(select(GameTheme).where(
        GameTheme.id == int(theme_id),
        GameTheme.game_id == game_id,
        GameTheme.owner_user_id == user_id,
        GameTheme.is_enabled == 1,
    ))
    if theme is None:
        raise HTTPException(404, "自定义主题不存在")
    return theme


def save_theme(
    db: Session, code: str, user_id: int, payload: GameThemeRequest, theme_id: str | None = None
) -> dict:
    """新增或替换主题。每次传完整的方块映射，移除的图片立即从主题中解除引用。"""
    begin_user_write(db, user_id)
    game = get_game(db, code)
    if not payload.tiles.keys() <= _THEME_KEYS.get(game.code, frozenset()):
        raise HTTPException(422, "方块等级不在当前游戏的可编辑范围内")

    tiles = {tile: int(asset_id) for tile, asset_id in payload.tiles.items()}
    asset_ids = set(tiles.values())
    if max(asset_ids) >= 2**64:
        raise HTTPException(422, "图片不存在或不属于当前账号")
    owned_ids = set(db.scalars(select(GameAsset.id).where(
        GameAsset.id.in_(asset_ids),
        or_(GameAsset.owner_user_id.is_(None), GameAsset.owner_user_id == user_id),
    )))
    if owned_ids != asset_ids:
        raise HTTPException(422, "图片不存在或不属于当前账号")

    if theme_id is None:
        theme = GameTheme(game_id=game.id, owner_user_id=user_id, name=payload.name, config_json={"tiles": tiles})
        db.add(theme)
    else:
        theme = _owned_theme(db, game.id, user_id, theme_id)
        theme.name = payload.name
        theme.config_json = {"tiles": tiles}

    db.flush()
    response = _serialize_themes(db, [theme])[0]
    db.commit()
    return response


def delete_theme(db: Session, code: str, user_id: int, theme_id: str) -> None:
    """软删除主题。图片可能被其他主题引用，素材生命周期独立处理。"""
    begin_user_write(db, user_id)
    game = get_game(db, code)
    _owned_theme(db, game.id, user_id, theme_id).is_enabled = 0
    db.commit()


def _serialize_score(record: GameScoreRecord) -> dict:
    return {
        "runId": record.run_id,
        "score": record.score,
        "rulesVersion": record.rules_version,
        "finishReason": record.finish_reason,
        "durationMs": record.duration_ms,
        "finishedAt": format_time(record.finished_at),
        "result": record.result_json,
    }


def _validate_score(code: str, payload: GameScoreRequest) -> dict:
    """按游戏验证个人成绩字段。玩法规则版本由 H5 与后端一起维护。"""
    if payload.rulesVersion != 1 or code not in _THEME_KEYS:
        raise HTTPException(422, "暂不支持该游戏规则版本")

    result = payload.result
    if code == "doll_merge":
        if result is None or result.keys() != {"maxLevel", "dropCount", "mergeCount"}:
            raise HTTPException(422, "娃娃合成屋成绩需包含最高等级、投放次数和合成次数")
        level, drops, merges = result["maxLevel"], result["dropCount"], result["mergeCount"]
        if (
            type(level) is not int or not 1 <= level <= _DOLL_LEVEL_COUNT
            or type(drops) is not int or not 1 <= drops <= 2**32 - 1
            or type(merges) is not int or not 0 <= merges < drops
            or payload.score % 4 or not 4 * merges <= payload.score <= 2**_DOLL_LEVEL_COUNT * merges
        ):
            raise HTTPException(422, "娃娃合成屋成绩数据超出规则范围")
        return result

    if result is None or result.keys() != {"maxTile", "moveCount"}:
        raise HTTPException(422, "2048 成绩需包含最大方块和有效步数")

    max_tile, move_count = result["maxTile"], result["moveCount"]
    if (
        payload.score < 0 or payload.score % 4
        or type(max_tile) is not int or not 2 <= max_tile <= 2**18 or max_tile & (max_tile - 1)
        or type(move_count) is not int or not 1 <= move_count <= 2**32 - 1
    ):
        raise HTTPException(422, "2048 成绩数据超出规则范围")
    return result


def save_score(db: Session, code: str, user_id: int, run_id: UUID, payload: GameScoreRequest) -> dict:
    """同账号的写入按用户行加锁，避免并发重试都尝试插入同一局。

    唯一键是最后一道保障。已存在的局始终返回首次结算结果，重试不会覆盖原分数。
    """
    begin_user_write(db, user_id)
    game = get_game(db, code)
    record = db.scalar(select(GameScoreRecord).where(
        GameScoreRecord.user_id == user_id,
        GameScoreRecord.game_id == game.id,
        GameScoreRecord.run_id == str(run_id),
    ))
    if record is None:
        result = _validate_score(game.code, payload)
        record = GameScoreRecord(
            game_id=game.id, user_id=user_id, run_id=str(run_id),
            rules_version=payload.rulesVersion, score=payload.score,
            finish_reason=payload.finishReason, duration_ms=payload.durationMs,
            finished_at=beijing_now().replace(microsecond=0), result_json=result,
        )
        db.add(record)
    response = _serialize_score(record)
    db.commit()
    return response


def list_scores(db: Session, game: GameCatalog, user_id: int, cursor: str | None, limit: int) -> dict:
    """历史以结算时间和主键稳定分页。最高分由全量已结算成绩计算。"""
    owned = (GameScoreRecord.user_id == user_id, GameScoreRecord.game_id == game.id)
    query = before_cursor(
        select(GameScoreRecord).where(*owned), GameScoreRecord.finished_at, GameScoreRecord.id, cursor
    )
    rows = list(db.scalars(query.order_by(GameScoreRecord.finished_at.desc(), GameScoreRecord.id.desc()).limit(limit + 1)))
    page = rows[:limit]
    return {
        "items": [_serialize_score(record) for record in page],
        "nextCursor": encode_cursor(page[-1].finished_at, page[-1].id) if len(rows) > limit else None,
        "bestScore": db.scalar(select(func.max(GameScoreRecord.score)).where(*owned)),
    }
