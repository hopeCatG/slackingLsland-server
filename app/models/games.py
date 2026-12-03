"""小游戏的 ORM 映射。字段以已上线的 game_ 建表脚本为准。"""

from datetime import datetime

from sqlalchemy import CHAR, JSON, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.mysql import BIGINT, BINARY, INTEGER, SMALLINT, TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class GameCatalog(Base):
    """大厅条目。code 是前后端约定的稳定路由标识。"""

    __tablename__ = "game_catalog"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(48))
    name: Mapped[str] = mapped_column(String(100))
    cover_url: Mapped[str | None] = mapped_column(String(500))
    is_enabled: Mapped[int] = mapped_column(TINYINT(unsigned=True), server_default="1")
    sort: Mapped[int] = mapped_column(INTEGER(unsigned=True), server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp(), onupdate=func.current_timestamp())
    revival: Mapped[int | None] = mapped_column(INTEGER, comment="游戏复活所需划水币")


class GameAsset(Base):
    """素材只持久化对象键。私有 COS 的访问地址在返回给用户时签发。"""

    __tablename__ = "game_asset"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    object_key: Mapped[str] = mapped_column(String(512))
    mime_type: Mapped[str] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    width: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    height: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())


class GameTheme(Base):
    """官方主题没有归属用户。私人主题的修改权限始终由 owner_user_id 决定。"""

    __tablename__ = "game_theme"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    game_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("game_catalog.id"))
    owner_user_id: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    code: Mapped[str | None] = mapped_column(String(48))
    name: Mapped[str] = mapped_column(String(100))
    config_json: Mapped[dict] = mapped_column(JSON)
    is_enabled: Mapped[int] = mapped_column(TINYINT(unsigned=True), server_default="1")
    sort: Mapped[int] = mapped_column(INTEGER(unsigned=True), server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp(), onupdate=func.current_timestamp())


class GameScoreRecord(Base):
    """通用成绩表。游戏专属字段由对应游戏的规则校验后写入 result_json。"""

    __tablename__ = "game_score_record"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    game_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("game_catalog.id"))
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    run_id: Mapped[str] = mapped_column(CHAR(36))
    rules_version: Mapped[int] = mapped_column(SMALLINT(unsigned=True))
    score: Mapped[int] = mapped_column(BIGINT)
    finish_reason: Mapped[str] = mapped_column(String(24))
    duration_ms: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime)
    result_json: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class GameWebTicket(Base):
    """票据摘要是主键，核销时以过期时间和 used_at 作为更新条件。"""

    __tablename__ = "game_web_ticket"

    token_hash: Mapped[bytes] = mapped_column(BINARY(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("wx_mini_user.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
