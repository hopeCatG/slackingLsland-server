"""游戏 API 的入参。游戏专属约束集中在服务层，方便接入下一款游戏。"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# BIGINT UNSIGNED 可能超过 JS 安全整数。API 中的行 ID 一律是十进制字符串。
AssetId = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,19}$")]
FinishReason = Literal["game_over", "player_finished", "early_exit"]
MAX_SAFE_INTEGER = 2**53 - 1


class GamePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class GameWebSessionRequest(GamePayload):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class GameThemeRequest(GamePayload):
    name: str = Field(min_length=1, max_length=100)
    tiles: dict[str, AssetId] = Field(min_length=1, max_length=32)


class GameScoreRequest(GamePayload):
    rulesVersion: int = Field(strict=True, ge=1, le=65535)
    score: int = Field(strict=True, ge=-MAX_SAFE_INTEGER, le=MAX_SAFE_INTEGER)
    finishReason: FinishReason
    durationMs: int = Field(strict=True, ge=0, le=2**32 - 1)
    result: dict[str, Any] | None = Field(default=None, max_length=8)


class GameRevivalRequest(GamePayload):
    """本局终盘、步数及用户看到并确认的价格。实际扣费金额由服务端读取。"""

    board: list[Annotated[int, Field(strict=True, ge=2, le=2**18)]] = Field(min_length=16, max_length=16)
    moveCount: int = Field(strict=True, ge=1, le=2**32 - 1)
    expectedCost: int = Field(strict=True, ge=1, le=2**31 - 1)


class DollRevivalPiece(GamePayload):
    id: int = Field(strict=True, ge=1, le=2**32 - 1)
    level: int = Field(strict=True, ge=1, le=10)
    # 圆形上沿的逻辑坐标乘以 1000，用整数保证保存与重试时结果一致。
    top: int = Field(strict=True, ge=-500_000, le=500_000)


class DollRevivalRequest(GamePayload):
    pieces: list[DollRevivalPiece] = Field(min_length=2, max_length=256)
    dropCount: int = Field(strict=True, ge=1, le=2**32 - 1)
    expectedCost: int = Field(strict=True, ge=1, le=2**31 - 1)
