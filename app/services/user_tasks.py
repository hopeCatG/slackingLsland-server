"""任务配置、进度、历史资格与奖励结算。新增事件从 record_task_event 接入。"""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mini_profile import TaskDefinition, UserAsset, UserTask
from app.models.personality import PersonalityReport
from app.services.assets import credit_asset
from app.services.inbox import stage_personal_message
from app.services.mini_profile_common import beijing_now, format_time

PERSONALITY_COMPLETED = "personality_completed"
TOOL_FAVORITED = "tool_favorited"


def cycle_key(task: TaskDefinition, now: datetime) -> str:
    if task.cycle_type == 2:
        return now.date().isoformat()
    if task.cycle_type == 3:
        year, week, _ = now.isocalendar()
        return f"{year}-W{week:02d}"
    return "once"


def enabled_definitions():
    return select(TaskDefinition).where(TaskDefinition.is_enabled == 1, TaskDefinition.cycle_type.in_((1, 2, 3)))


def complete_task(progress: UserTask, task: TaskDefinition, now: datetime) -> None:
    progress.completed_at = now
    progress.reward_coins = task.reward_coins
    progress.reward_xp = task.reward_xp


def record_task_event(db: Session, user_id: int, event_type: str, now: datetime) -> None:
    """只在源业务第一次成功时调用，源业务与任务进度一起提交。

    调用者必须先锁用户行。完成时冻结奖励，运营随后调价只影响未完成任务。
    例如报告重复提交直接返回已有报告，收藏重复 PUT 直接返回已收藏，
    都不会再向这里推送一次事件。
    """
    tasks = db.scalars(enabled_definitions().where(TaskDefinition.event_type == event_type)).all()
    for task in tasks:
        key = cycle_key(task, now)
        progress = db.scalar(select(UserTask).where(
            UserTask.user_id == user_id, UserTask.task_id == task.id, UserTask.cycle_key == key,
        ))
        if progress is None:
            progress = UserTask(
                user_id=user_id, task_id=task.id, cycle_key=key, progress=0, created_at=now, updated_at=now,
            )
            db.add(progress)
        if progress.completed_at is None:
            progress.progress += 1
            progress.updated_at = now
            if progress.progress >= task.target_count:
                complete_task(progress, task, now)


def historical_first_report(db: Session, user_id: int, task: TaskDefinition) -> bool:
    # 仅给上线前已经有报告的用户补齐一次性首测资格。历史报告没有奖励快照，
    # 以领取时配置结算；日任务等后续活动从启用后的源事件开始累计。
    if task.task_key != "first_personality" or task.cycle_type != 1 or task.target_count != 1:
        return False
    return db.scalar(select(PersonalityReport.id).where(PersonalityReport.user_id == user_id).limit(1)) is not None


def list_tasks(db: Session, user_id: int, now: datetime) -> list[dict]:
    definitions = db.scalars(enabled_definitions().order_by(TaskDefinition.id)).all()
    if not definitions:
        return []
    keys = {task.id: cycle_key(task, now) for task in definitions}
    current_rows = db.scalars(select(UserTask).where(
        UserTask.user_id == user_id, UserTask.task_id.in_(keys), UserTask.cycle_key.in_(set(keys.values())),
    )).all()
    current = {row.task_id: row for row in current_rows if row.cycle_key == keys[row.task_id]}
    items = []
    for task in definitions:
        row = current.get(task.id)
        legacy = row is None and historical_first_report(db, user_id, task)
        completed = legacy or (row is not None and row.completed_at is not None)
        claimed = row is not None and row.claimed_at is not None
        items.append({
            "taskKey": task.task_key, "title": task.title, "description": task.description,
            "cycleKey": keys[task.id], "progress": row.progress if row else int(legacy),
            "target": task.target_count, "status": "claimed" if claimed else "claimable" if completed else "inProgress",
            "reward": {
                "coins": row.reward_coins if row and row.reward_coins is not None else task.reward_coins,
                "xp": row.reward_xp if row and row.reward_xp is not None else task.reward_xp,
            },
            "completedAt": format_time(row.completed_at) if row else None,
            "claimedAt": format_time(row.claimed_at) if row else None,
        })
    return items


def claim_task(db: Session, user_id: int, task_key: str, expected_cycle: str | None) -> dict:
    """在一次事务内领取任务、发放资产并生成到账消息。重复调用返回原奖励。"""
    now = beijing_now().replace(microsecond=0)
    task = db.scalar(select(TaskDefinition).where(TaskDefinition.task_key == task_key))
    if task is None or task.cycle_type not in (1, 2, 3):
        raise HTTPException(404, "任务不存在")
    key = cycle_key(task, now)
    if expected_cycle and expected_cycle != key:
        raise HTTPException(409, "任务周期已变化，请刷新后重试")
    row = db.scalar(select(UserTask).where(
        UserTask.user_id == user_id, UserTask.task_id == task.id, UserTask.cycle_key == key,
    ))
    if row is None and task.is_enabled and historical_first_report(db, user_id, task):
        row = UserTask(user_id=user_id, task_id=task.id, cycle_key=key, progress=1, created_at=now, updated_at=now)
        complete_task(row, task, now)
        db.add(row)
    if row is None or row.completed_at is None:
        raise HTTPException(409, "任务尚未完成")
    if row.reward_coins is None or row.reward_xp is None:
        raise HTTPException(409, "任务奖励记录缺失，请联系运营核查")
    already_claimed = row.claimed_at is not None
    if not already_claimed:
        row.claimed_at = row.updated_at = now
        db.flush()
        asset = credit_asset(
            db, user_id, coins=row.reward_coins, xp=row.reward_xp, source_type="task_claim",
            source_id=row.id, description=f"任务奖励 · {task.title}", now=now,
        )
        summary = f"已获得 {row.reward_coins} 划水币和 {row.reward_xp} XP"
        stage_personal_message(
            db, user_id, category="reward", dedup_key=f"task_reward:{row.id}",
            title="任务奖励已到账", summary=summary, content=f"「{task.title}」任务奖励已到账。{summary}。",
            target_type="wallet", now=now,
        )
    else:
        asset = db.get(UserAsset, user_id)
    db.commit()
    return {
        "taskKey": task.task_key, "alreadyClaimed": already_claimed, "claimedAt": format_time(row.claimed_at),
        "reward": {"coins": row.reward_coins, "xp": row.reward_xp},
        "balance": asset.coin_balance if asset else 0, "totalXp": asset.total_xp if asset else 0,
    }
