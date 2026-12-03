"""小游戏 HTTP 入口。小程序与 H5 分别使用不同用途的登录令牌。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, HTTPException, Path, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.users import get_current_user
from app.core.response import success_response
from app.database import get_db
from app.models.mini_user import WxMiniUser
from app.schemas.games import DollRevivalRequest, GameRevivalRequest, GameScoreRequest, GameThemeRequest, GameWebSessionRequest
from app.services import game_revival, games
from app.services.game_assets import upload_game_asset
from app.services.game_auth import exchange_web_ticket, issue_game_session, issue_web_ticket, optional_game_user

router = APIRouter(prefix="/games", tags=["小游戏"])
Database = Annotated[Session, Depends(get_db)]
GameCode = Annotated[str, Path(pattern=r"^[a-z0-9_-]{1,48}$")]
ThemeId = Annotated[str, Path(pattern=r"^[1-9][0-9]{0,19}$")]


def _game_user(db: Database, authorization: Annotated[str | None, Header()] = None) -> int | None:
    return optional_game_user(db, authorization)


def _require_game_user(user_id: Annotated[int | None, Depends(_game_user)]) -> int:
    if user_id is None:
        raise HTTPException(401, "请从微信小程序打开游戏以同步数据")
    return user_id


GameUser = Annotated[int, Depends(_require_game_user)]
OptionalGameUser = Annotated[int | None, Depends(_game_user)]


@router.post("/web-ticket", summary="领取 H5 一次性入场票据")
def web_ticket(db: Database, user: Annotated[WxMiniUser, Depends(get_current_user)], response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return success_response(issue_web_ticket(db, user.id))


@router.post("/web-session", summary="用入场票据建立 H5 会话")
def web_session(payload: GameWebSessionRequest, db: Database, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return success_response(exchange_web_ticket(db, payload.token))


@router.post("/mini-session", summary="小程序登录态换取原生游戏会话")
def mini_session(user: Annotated[WxMiniUser, Depends(get_current_user)], response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return success_response(issue_game_session(user.id))


@router.get("", summary="游戏大厅")
def list_catalog(db: Database) -> dict:
    return success_response({"items": games.list_games(db)})


@router.post("/assets", summary="上传自定义方块图片")
def upload_asset(db: Database, user_id: GameUser, file: Annotated[UploadFile, File()]) -> dict:
    return success_response(upload_game_asset(db, user_id, file))


@router.get("/{code}/themes", summary="读取可用的官方及个人主题")
def list_themes(code: GameCode, db: Database, user_id: OptionalGameUser, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return success_response({"items": games.list_themes(db, games.get_game(db, code), user_id)})


@router.post("/{code}/themes", summary="创建自定义主题")
def create_theme(code: GameCode, payload: GameThemeRequest, db: Database, user_id: GameUser) -> dict:
    return success_response(games.save_theme(db, code, user_id, payload))


@router.patch("/{code}/themes/{theme_id}", summary="保存自定义主题修改")
@router.put("/{code}/themes/{theme_id}", summary="保存小程序自定义主题修改")
def update_theme(code: GameCode, theme_id: ThemeId, payload: GameThemeRequest, db: Database, user_id: GameUser) -> dict:
    return success_response(games.save_theme(db, code, user_id, payload, theme_id))


@router.delete("/{code}/themes/{theme_id}", summary="删除自定义主题")
def delete_theme(code: GameCode, theme_id: ThemeId, db: Database, user_id: GameUser) -> dict:
    games.delete_theme(db, code, user_id, theme_id)
    return success_response()


@router.get("/{code}/revival", summary="读取游戏复活费用和当前划水币")
def get_revival(code: GameCode, db: Database, user_id: GameUser, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return success_response(game_revival.get_quote(db, code, user_id))


@router.put("/{code}/revival/{run_id}", summary="消耗划水币并复活本局")
def revive_game(
    code: GameCode, run_id: UUID, payload: GameRevivalRequest | DollRevivalRequest, db: Database, user_id: GameUser,
) -> dict:
    return success_response(game_revival.revive(db, code, user_id, run_id, payload))


@router.put("/{code}/scores/{run_id}", summary="幂等结算单局成绩")
def finish_score(code: GameCode, run_id: UUID, payload: GameScoreRequest, db: Database, user_id: GameUser) -> dict:
    return success_response(games.save_score(db, code, user_id, run_id, payload))


@router.get("/{code}/scores", summary="个人最高分与游戏历史")
def list_scores(
    code: GameCode, db: Database, user_id: GameUser, response: Response,
    cursor: Annotated[str | None, Query(max_length=160)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return success_response(games.list_scores(db, games.get_game(db, code), user_id, cursor, limit))
