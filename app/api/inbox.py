"""站内消息客户端接口。获取列表和详情不会产生已读记录。"""

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.users import get_current_user
from app.core.response import success_response
from app.database import get_db
from app.models.mini_profile import InboxRead
from app.models.mini_user import WxMiniUser
from app.services.inbox import get_message, list_messages, mark_all_read, mark_read, serialize_message, unread_count
from app.services.mini_profile_common import beijing_now, begin_user_write

router = APIRouter(prefix="/messages", tags=["站内消息"])


@router.get("", summary="获取站内消息列表")
def get_inbox(
    cursor: str | None = Query(None, max_length=160), limit: int = Query(20, ge=1, le=50),
    unread_only: bool = False, category: str | None = Query(None, max_length=32),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    return success_response(data=list_messages(db, user.id, limit, cursor, unread_only, category))


@router.get("/unread-count", summary="获取站内消息未读数")
def get_unread_count(db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    return success_response(data={"unreadCount": unread_count(db, user.id)})


@router.post("/read-all", summary="标记当前可见的消息为已读")
def post_read_all(db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user)) -> dict:
    user_id = user.id
    begin_user_write(db, user_id)
    return success_response(data=mark_all_read(db, user_id))


@router.get("/{message_id}", summary="获取消息正文和当前用户的已读时间")
def get_detail(
    message_id: int = Path(ge=1, le=2**64 - 1),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    message = get_message(db, user.id, message_id, beijing_now())
    receipt = db.get(InboxRead, (user.id, message_id))
    return success_response(data=serialize_message(message, receipt.read_at if receipt else None, detail=True))


@router.put("/{message_id}/read", summary="记录单条消息的首次已读时间")
def put_read(
    message_id: int = Path(ge=1, le=2**64 - 1),
    db: Session = Depends(get_db), user: WxMiniUser = Depends(get_current_user),
) -> dict:
    user_id = user.id
    begin_user_write(db, user_id)
    return success_response(data=mark_read(db, user_id, message_id))
