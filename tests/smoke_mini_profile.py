"""Run personal-center and inbox regressions with an isolated in-memory database."""

import re
import sys
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.dialects.mysql import BIGINT, INTEGER, TINYINT
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

SERVER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVER))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.mini_profile import AssetLog, InboxMessage, InboxRead, UserFeedback  # noqa: E402
from app.models.mini_user import WxMiniUser  # noqa: E402
from app.models.personality import PersonalityAttempt, PersonalityReport, PersonalityTest, PersonalityTestVersion  # noqa: E402
from app.services.mini_profile_common import beijing_now  # noqa: E402
from app.services.wechat_auth import create_access_token  # noqa: E402


def sqlite_integer(*args, **kwargs) -> str:
    return "INTEGER"


def prepare_db(engine) -> None:
    # Reuse official seed values. SQLite uses different syntax for conflict handling.
    seed = (SERVER / "sql/20261202_seed_wx_profile_defaults.sql").read_text(encoding="utf-8")
    statements = re.findall(r"^INSERT INTO.*?ON DUPLICATE KEY UPDATE[^;]+;", seed, re.M | re.S)
    assert len(statements) == 2
    with Session(engine) as db:
        connection = db.connection()
        for table, columns in (
            ("wx_user_asset_log", "user_id,source_type,source_id"),
            ("wx_user_checkin", "user_id,checkin_date"),
            ("wx_task_definition", "task_key"),
            ("wx_user_task", "user_id,task_id,cycle_key"),
            ("wx_user_favorite", "user_id,tool_key"),
            ("wx_inbox_message", "dedup_key"),
        ):
            connection.exec_driver_sql(f"CREATE UNIQUE INDEX uq_{table} ON {table} ({columns})")
        for statement in statements:
            values = statement.split("ON DUPLICATE KEY UPDATE")[0]
            connection.exec_driver_sql(values.replace("INSERT INTO", "INSERT OR IGNORE INTO", 1))
        db.add_all([WxMiniUser(id=1, openid="first"), WxMiniUser(id=2, openid="second")])
        db.flush()
        now = beijing_now().replace(microsecond=0)
        for message_id, audience, owner, release, expiry in (
            (10, 1, None, now - timedelta(days=1), None),
            (11, 2, 1, now - timedelta(hours=1), None),
            (12, 2, 2, now - timedelta(hours=1), None),
            (13, 1, None, now + timedelta(hours=1), None),
            (14, 1, None, now - timedelta(hours=2), now - timedelta(hours=1)),
        ):
            db.add(InboxMessage(
                id=message_id, category="system", audience_type=audience, recipient_user_id=owner,
                title=f"Test {message_id}", summary="Preview", content="Content", status=1,
                published_at=release, expires_at=expiry, created_at=now, updated_at=now,
            ))
        db.commit()


def exercise(client: TestClient, engine) -> None:
    def call(method, path, owner=1, code=200, **kwargs):
        headers = {"Authorization": "Bearer " + create_access_token(owner)} if owner else {}
        response = client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        assert response.status_code == code, (method, path, response.status_code, response.text)
        return response.json()["data"]

    assert call("GET", "/help/faq", None)["items"]
    call("GET", "/users/me/overview", None, 401)
    assert call("GET", "/users/me/overview")["unreadCount"] == 2
    first = call("POST", "/checkins")
    assert first["balance"] == 5 and first["reward"] == {"coins": 5, "xp": 20}
    assert call("POST", "/checkins")["alreadyCheckedIn"]
    assert call("GET", "/checkins")["dates"] == [first["date"]]
    call("GET", "/checkins?month=2026-13", code=422)
    call("POST", "/tasks/first_favorite/claim", code=409)
    call("PUT", "/favorites/tools/personality")
    call("PUT", "/favorites/tools/personality")
    call("DELETE", "/favorites/tools/personality")
    call("PUT", "/favorites/tools/answer_book")
    assert call("GET", "/favorites")["items"][0]["title"]
    assert call("GET", "/users/me/overview")["favoriteCount"] == 1
    claim = call("POST", "/tasks/first_favorite/claim?cycle_key=once")
    assert claim["balance"] == 10 and claim["totalXp"] == 40
    assert call("POST", "/tasks/first_favorite/claim")["alreadyClaimed"]
    ledger = call("GET", "/wallet?limit=1")
    assert ledger["balance"] == 10 and len(ledger["items"]) == 1 and ledger["nextCursor"]
    assert call("GET", "/wallet", params={"cursor": ledger["nextCursor"]})["items"][0]["sourceType"] == "checkin"
    call("GET", "/wallet?cursor=invalid", code=422)

    assert call("GET", "/messages/10")["readAt"] is None
    assert call("GET", "/messages/unread-count")["unreadCount"] == 3
    for hidden in (12, 13, 14):
        call("GET", f"/messages/{hidden}", code=404)
        call("PUT", f"/messages/{hidden}/read", code=404)
    page = call("GET", "/messages?unread_only=true&limit=1")
    assert page["nextCursor"] and len(page["items"]) == 1
    assert len(call("GET", "/messages", params={"cursor": page["nextCursor"]})["items"]) == 2
    original = call("PUT", "/messages/10/read")["readAt"]
    assert len(call("GET", "/messages?unread_only=true")["items"]) == 2
    assert call("POST", "/messages/read-all") == {"updatedCount": 2, "unreadCount": 0}
    assert call("POST", "/messages/read-all") == {"updatedCount": 0, "unreadCount": 0}
    assert call("PUT", "/messages/10/read")["readAt"] == original
    assert call("GET", "/messages/10", owner=2)["readAt"] is None
    assert call("GET", "/messages/unread-count", owner=2)["unreadCount"] == 2

    feedback = call("POST", "/feedback", json={"category": "suggestion", "content": " test "})
    assert len(feedback["feedbackNo"]) == 26
    call("POST", "/feedback", code=422, json={"category": "suggestion", "content": " "})
    with patch("app.api.auth.exchange_code", new=AsyncMock(return_value=("new-user", None))):
        call("POST", "/auth/wechat/login", None, json={"code": "mock"})
        registered = call("POST", "/auth/wechat/login", None, json={
            "code": "mock", "nickname": "New", "avatar_url": "https://example.com/a",
        })
        again = call("POST", "/auth/wechat/login", None, json={"code": "mock"})
    assert registered["user"]["isNew"] and not again["user"]["isNew"]
    assert len(call("GET", "/messages?category=welcome", owner=registered["user"]["id"])["items"]) == 1

    assert call("GET", "/personality-tests/worker", None)["questionCount"] == 8
    entry = call("POST", "/personality-tests/worker/attempts")
    attempt_path = "/personality-tests/worker/attempts/" + entry["attemptId"]
    question = entry["question"]
    while question:
        answer = call("PUT", attempt_path + "/answers/" + str(question["id"]), json={
            "optionId": question["options"][0]["id"],
        })
        question = answer["question"]
    report = call("POST", attempt_path + "/submit")
    assert call("POST", attempt_path + "/submit")["reportId"] == report["reportId"]
    assert call("GET", "/personality-tests/worker/reports")["total"] == 1
    report_path = "/personality-tests/worker/reports/" + report["reportId"]
    assert call("GET", report_path)["result"]["title"]
    call("GET", report_path, owner=2, code=404)
    assert call("GET", "/tasks")["items"][0]["status"] == "claimable"
    assert call("POST", "/tasks/first_personality/claim")["balance"] == 30
    assert call("GET", "/users/me/overview")["growth"]["level"] == 2

    with Session(engine) as db:
        now = beijing_now()
        attempt = PersonalityAttempt(
            attempt_no="legacy", user_id=2, test_id=db.scalar(select(PersonalityTest.id)),
            test_version_id=db.scalar(select(PersonalityTestVersion.id)), question_count=8,
            status=1, expires_at=now, submitted_at=now,
        )
        db.add(attempt)
        db.flush()
        db.add(PersonalityReport(
            report_no="legacy", attempt_id=attempt.id, user_id=2, result_code="test",
            report_snapshot_json={"title": "Legacy"}, share_token="l" * 32,
        ))
        db.commit()
    assert call("GET", "/users/me/overview", owner=2)["claimableTaskCount"] == 1
    assert call("POST", "/tasks/first_personality/claim", owner=2)["balance"] == 20
    assert call("POST", "/tasks/first_personality/claim", owner=2)["alreadyClaimed"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(AssetLog)) == 4
        assert db.scalar(select(func.count()).select_from(InboxRead)) == 3
        assert db.scalar(select(UserFeedback.content)) == "test"


def main() -> None:
    for column_type in (BIGINT, INTEGER, TINYINT):
        compiles(column_type, "sqlite")(sqlite_integer)
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    def db_override():
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            yield db

    Base.metadata.create_all(engine)
    prepare_db(engine)
    app.dependency_overrides[get_db] = db_override
    try:
        with TestClient(app) as client:
            exercise(client, engine)
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
    print("Personal center and inbox smoke test passed (SQLite).")


if __name__ == "__main__":
    main()
