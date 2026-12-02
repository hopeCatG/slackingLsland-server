"""个人中心模型，字段对应 server/sql 中已经部署的 MySQL 表。"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.mysql import BIGINT, INTEGER, TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class UserAsset(Base):
    __tablename__ = "wx_user_asset"

    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"), primary_key=True, autoincrement=False)
    coin_balance: Mapped[int] = mapped_column(BIGINT(unsigned=True), default=0)
    total_xp: Mapped[int] = mapped_column(BIGINT(unsigned=True), default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class AssetLog(Base):
    __tablename__ = "wx_user_asset_log"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_user_asset.user_id"))
    coin_delta: Mapped[int] = mapped_column(BIGINT)
    xp_delta: Mapped[int] = mapped_column(BIGINT)
    coin_balance_after: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    total_xp_after: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    source_type: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    description: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class UserCheckin(Base):
    __tablename__ = "wx_user_checkin"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    checkin_date: Mapped[date] = mapped_column(Date)
    streak_days: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    checked_in_at: Mapped[datetime] = mapped_column(DateTime)


class TaskDefinition(Base):
    __tablename__ = "wx_task_definition"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    task_key: Mapped[str] = mapped_column(String(48))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(255))
    event_type: Mapped[str] = mapped_column(String(32))
    target_count: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    cycle_type: Mapped[int] = mapped_column(TINYINT(unsigned=True))
    reward_coins: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    reward_xp: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    is_enabled: Mapped[int] = mapped_column(TINYINT(unsigned=True))


class UserTask(Base):
    __tablename__ = "wx_user_task"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    task_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_task_definition.id"))
    cycle_key: Mapped[str] = mapped_column(String(16))
    progress: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    reward_coins: Mapped[int | None] = mapped_column(INTEGER(unsigned=True))
    reward_xp: Mapped[int | None] = mapped_column(INTEGER(unsigned=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class UserFavorite(Base):
    __tablename__ = "wx_user_favorite"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    tool_key: Mapped[str] = mapped_column(String(48))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class UserFeedback(Base):
    __tablename__ = "wx_user_feedback"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    feedback_no: Mapped[str] = mapped_column(String(26))
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    category: Mapped[str] = mapped_column(String(32))
    content: Mapped[str] = mapped_column(Text)
    contact: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[int] = mapped_column(TINYINT(unsigned=True))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class InboxMessage(Base):
    __tablename__ = "wx_inbox_message"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(32))
    audience_type: Mapped[int] = mapped_column(TINYINT(unsigned=True))
    recipient_user_id: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    dedup_key: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str | None] = mapped_column(String(32))
    target_key: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[int] = mapped_column(TINYINT(unsigned=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class InboxRead(Base):
    __tablename__ = "wx_inbox_message_read"

    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"), primary_key=True)
    message_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_inbox_message.id"), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime)
