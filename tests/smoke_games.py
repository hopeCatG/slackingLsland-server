"""隔离环境小游戏回归：验证一次性票据、主题权限和成绩幂等。"""

import hashlib
import sys
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.mysql import BIGINT, INTEGER, SMALLINT, TINYINT
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base, get_db
from app.main import app
from app.models.games import GameAsset, GameCatalog, GameScoreRecord, GameTheme, GameWebTicket
from app.models.mini_user import WxMiniUser
from app.services.mini_profile_common import beijing_now
from app.services.wechat_auth import create_access_token


def sqlite_integer(*args, **kwargs):
    return "INTEGER"


def exercise(client: TestClient, engine) -> None:
    def call(method, path, token=None, status=200, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        assert response.status_code == status, (method, path, response.status_code, response.text)
        return response.json()["data"]

    def ticket_for(user_id):
        return call("POST", "/games/web-ticket", create_access_token(user_id))["token"]

    def exchange(ticket):
        return call("POST", "/games/web-session", json={"token": ticket})

    assert call("GET", "/games")["items"][0]["code"] == "2048"
    assert [theme["code"] for theme in call("GET", "/games/2048/themes")["items"]] == ["classic", "cats"]
    ticket = ticket_for(1)
    data = exchange(ticket)
    assert data["userId"] == "1"
    account1 = data["accessToken"]
    account2 = exchange(ticket_for(2))["accessToken"]
    call("POST", "/games/web-session", status=401, json={"token": ticket})
    call("POST", "/games/web-ticket", account1, status=401)
    call("GET", "/games/2048/scores", create_access_token(1), status=401)

    expired = ticket_for(1)
    with Session(engine) as db:
        row = db.get(GameWebTicket, hashlib.sha256(expired.encode("ascii")).digest())
        row.expires_at = beijing_now() - timedelta(seconds=5)
        db.commit()
    call("POST", "/games/web-session", status=401, json={"token": expired})

    cos = Mock()
    cos.get_presigned_url.side_effect = lambda **kwargs: "https://example.test/" + kwargs["Key"]
    image = BytesIO()
    Image.new("RGBA", (600, 400), (50, 22, 74, 120)).save(image, "PNG")
    with patch("app.services.game_assets.get_cos_client", return_value=(cos, "sample-bucket", "")):
        files = {"file": ("test.png", image.getvalue(), "image/png")}
        asset = call("POST", "/games/assets", account1, files=files)
        assert (asset["width"], asset["height"]) == (512, 341)
        assert cos.put_object.call_args.kwargs["ACL"] == "private"
        call("POST", "/games/assets", account1, status=422, files={"file": ("fake.png", b"fake", "image/png")})

        payload = {"name": "我的主题", "tiles": {"2": asset["id"]}}
        call("POST", "/games/2048/themes", account2, status=422, json=payload)
        theme = call("POST", "/games/2048/themes", account1, json=payload)
        theme_path = "/games/2048/themes/" + theme["id"]
        assert theme["tiles"]["2"]["url"].startswith("https://example.test/game-tiles/1/")
        assert len(call("GET", "/games/2048/themes", account1)["items"]) == 3
        assert len(call("GET", "/games/2048/themes", account2)["items"]) == 2
        call("DELETE", theme_path, account2, status=404)
        payload["name"] = "重新命名"
        assert call("PATCH", theme_path, account1, json=payload)["name"] == "重新命名"
        call("DELETE", theme_path, account1)
        assert len(call("GET", "/games/2048/themes", account1)["items"]) == 2

    score_path = "/games/2048/scores/"
    first = {
        "rulesVersion": 1, "score": 36, "finishReason": "game_over",
        "durationMs": 2400, "result": {"maxTile": 16, "moveCount": 12},
    }
    first_path = score_path + str(uuid4())
    assert call("PUT", first_path, account1, json=first)["score"] == 36
    assert call("PUT", first_path, account1, json={**first, "score": 52})["score"] == 36
    call("PUT", score_path + str(uuid4()), account1, status=422, json={**first, "score": 5})
    call("PUT", score_path + str(uuid4()), account1, json={**first, "score": 52})
    page = call("GET", "/games/2048/scores?limit=1", account1)
    assert page["bestScore"] == 52 and len(page["items"]) == 1 and page["nextCursor"]
    second_page = call("GET", "/games/2048/scores", account1, params={"cursor": page["nextCursor"]})
    assert second_page["items"][0]["score"] == 36
    assert not call("GET", "/games/2048/scores", account2)["items"]
    with Session(engine) as db:
        assert len(list(db.scalars(select(GameScoreRecord)))) == 2


def main():
    for column_type in (BIGINT, INTEGER, SMALLINT, TINYINT):
        compiles(column_type, "sqlite")(sqlite_integer)
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.connection().exec_driver_sql(
            "CREATE UNIQUE INDEX test_score_run ON game_score_record (user_id, game_id, run_id)"
        )
        db.add_all([WxMiniUser(id=1, openid="first"), WxMiniUser(id=2, openid="second")])
        db.add(GameCatalog(id=1, code="2048", name="2048"))
        db.flush()
        db.add(GameAsset(
            id=1, object_key="builtin/2048/cats/2.jpg",
            mime_type="image/jpeg", byte_size=9518, width=192, height=192,
        ))
        db.add_all([
            GameTheme(game_id=1, code="classic", name="经典数字", config_json={"tiles": {}}),
            GameTheme(game_id=1, code="cats", name="猫猫", config_json={"tiles": {"2": 1}}),
        ])
        db.commit()

    def test_db():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app) as client:
            exercise(client, engine)
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
    print("Games smoke checks passed.")


if __name__ == "__main__":
    main()
