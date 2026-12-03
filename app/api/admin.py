"""管理员入口。每个请求都从数据库验证当前身份与管理员标记。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.users import get_current_user
from app.core.response import success_response
from app.database import get_db
from app.models.mini_user import WxMiniUser
from app.services.admin_wallet import adjust_wallet, find_users

router = APIRouter(prefix="/admin", tags=["管理员"])
Database = Annotated[Session, Depends(get_db)]
UserId = Annotated[str, Path(pattern=r"^[1-9][0-9]{0,19}$")]
RequestId = Annotated[str, Path(pattern=r"^[a-z0-9-]{12,64}$")]
MAX_SAFE_INTEGER = 2**53 - 1


class WalletAdjustment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    delta: int = Field(strict=True, ge=-MAX_SAFE_INTEGER, le=MAX_SAFE_INTEGER)
    reason: str = Field(default="", max_length=120)


def get_admin(user: Annotated[WxMiniUser, Depends(get_current_user)]) -> int:
    if user.is_admin != 1:
        raise HTTPException(403, "需要管理员权限")
    return user.id


AdminId = Annotated[int, Depends(get_admin)]


@router.get("/access", summary="验证当前账号是否有管理员权限")
def admin_access(admin_id: AdminId, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return success_response({"userId": str(admin_id)})


@router.get("/users", summary="按昵称或用户 ID 查找可调整余额的用户")
def search_users(
    keyword: Annotated[str, Query(min_length=1, max_length=100)],
    db: Database, _admin_id: AdminId, response: Response,
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    keyword = keyword.strip()
    if not keyword:
        raise HTTPException(422, "请输入昵称或用户 ID")
    return success_response(find_users(db, keyword))


@router.put("/users/{user_id}/wallet-adjustments/{request_id}", summary="幂等增减用户划水币")
def update_wallet(
    user_id: UserId, request_id: RequestId, payload: WalletAdjustment, db: Database, admin_id: AdminId,
) -> dict:
    return success_response(adjust_wallet(db, admin_id, int(user_id), request_id, payload.delta, payload.reason))
