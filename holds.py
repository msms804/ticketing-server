"""좌석 선점(hold) 핵심 로직 — 동시성/oversell 방지.

이 프로젝트의 핵심. oversell은 반드시 DB의 원자적 조건부 UPDATE로 막는다
(앱단 if 체크 금지 — 레이스). SQLAlchemy ORM update()로 작성해 SQLite/Postgres
양쪽에 이식 가능하다.

설계:
- hold_id = seat_id (1인 1좌석이라 좌석당 hold 1개뿐, 별도 holds 테이블 없음)
- 만료 = lazy (백그라운드 태스크 없음). 획득 조건과 읽기에서 처리.
- 1인 1좌석 = 전역 (유저는 유효 hold를 통틀어 1개만). 새로 잡으면 이전 것 자동 해제.
- 타이머 승계 = 세션 살아있는 동안 좌석 교체 시 expires 물려받음(연장 X, 악용 방지).
  이전 hold가 만료됐으면 승계하지 않고 새로 7분.
"""

from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

import models
from database import utcnow

# 예매 세션 타이머 (좌석선택~결제 전체를 덮음)
HOLD_DURATION = timedelta(minutes=7)


def effective_status(status: str, hold_expires_at: datetime | None, now: datetime) -> str:
    """만료를 반영한 좌석의 실효 상태를 계산한다(lazy 만료 읽기용).

    HELD인데 만료 시각이 지났으면 AVAILABLE로 본다. DB 값은 그대로 두고
    응답 시점에만 내려서 보여준다.

    Args:
        status: DB에 저장된 좌석 상태(AVAILABLE/HELD/SOLD).
        hold_expires_at: 좌석의 hold 만료 시각(없으면 None).
        now: 현재 서버 시각(naive UTC).

    Returns:
        실효 상태 문자열. 만료된 HELD면 "AVAILABLE", 아니면 원래 status.
    """
    if status == "HELD" and hold_expires_at is not None and hold_expires_at < now:
        return "AVAILABLE"
    return status


def acquire_hold(db: Session, user_id: int, schedule_id: int, seat_id: int) -> dict:
    """좌석을 원자적으로 선점한다. oversell을 DB 조건부 UPDATE로 방지한다.

    전역 1인 1좌석: 유저가 이미 유효하게 잡은 다른 좌석이 있으면 자동 해제하고,
    그 만료 시각을 새 좌석에 승계한다(연장 X). 이미 잡은 좌석을 다시 선점하면
    변화 없이 멱등하게 성공한다.

    Args:
        db: DB 세션.
        user_id: 선점을 요청한 유저 PK.
        schedule_id: 좌석이 속해야 하는 회차 PK(경로와 좌석 일치 검증용).
        seat_id: 선점할 좌석 PK.

    Returns:
        결과 dict. 키: expires_at(datetime), schedule_id(int),
        released(list[tuple[seat_id, schedule_id]] — 해제된 이전 좌석들),
        broadcast_target(bool — 타겟 좌석 seat_update 발행 필요 여부).

    Raises:
        HTTPException: 좌석이 없거나 해당 회차 소속이 아니면 404,
            이미 점유(다른 유저의 유효 hold/판매)면 409.
    """
    now = utcnow()

    target = (
        db.query(models.Seat)
        .filter(models.Seat.id == seat_id, models.Seat.schedule_id == schedule_id)
        .first()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Seat not found")
    target_schedule_id = target.schedule_id

    # 이 유저가 현재 유효하게 잡고 있는 좌석(전역). 값만 먼저 확보(커밋 후 접근 방지).
    prev = (
        db.query(models.Seat)
        .filter(
            models.Seat.held_by == user_id,
            models.Seat.status == "HELD",
            models.Seat.hold_expires_at > now,
        )
        .first()
    )
    prev_id = prev.id if prev else None
    prev_schedule_id = prev.schedule_id if prev else None
    prev_expires = prev.hold_expires_at if prev else None

    # 멱등: 이미 잡은 좌석을 다시 선점 → 변화 없이 기존 hold 반환
    if prev_id == seat_id:
        return {
            "expires_at": prev_expires,
            "schedule_id": target_schedule_id,
            "released": [],
            "broadcast_target": False,
        }

    # 승계: 유효한 이전 hold 있으면 물려받고, 없으면 새로 7분
    expires = prev_expires if prev_id is not None else now + HOLD_DURATION

    # 원자적 획득 — AVAILABLE이거나 만료된 HELD일 때만 성공. 0행이면 이미 점유.
    won = (
        db.query(models.Seat)
        .filter(
            models.Seat.id == seat_id,
            or_(
                models.Seat.status == "AVAILABLE",
                and_(
                    models.Seat.status == "HELD",
                    models.Seat.hold_expires_at < now,
                ),
            ),
        )
        .update(
            {"status": "HELD", "held_by": user_id, "hold_expires_at": expires},
            synchronize_session=False,
        )
    )
    if won == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="Seat not available")

    # 이전 좌석 해제 (타겟과 다를 때만). held_by 확인으로 남의 좌석 오해제 방지.
    released: list[tuple[int, int]] = []
    if prev_id is not None and prev_id != seat_id:
        freed = (
            db.query(models.Seat)
            .filter(models.Seat.id == prev_id, models.Seat.held_by == user_id)
            .update(
                {"status": "AVAILABLE", "held_by": None, "hold_expires_at": None},
                synchronize_session=False,
            )
        )
        if freed:
            released.append((prev_id, prev_schedule_id))

    db.commit()
    return {
        "expires_at": expires,
        "schedule_id": target_schedule_id,
        "released": released,
        "broadcast_target": True,
    }


def release_hold(db: Session, user_id: int, seat_id: int) -> tuple[bool, int | None]:
    """유저 본인이 잡은 HELD 좌석을 해제한다. 멱등하다.

    Args:
        db: DB 세션.
        user_id: 요청 유저 PK.
        seat_id: 해제할 좌석 PK(= hold_id).

    Returns:
        (released, schedule_id) 튜플. released는 실제로 해제됐는지 여부,
        schedule_id는 브로드캐스트용 좌석 회차(좌석이 없으면 None).
    """
    seat = db.query(models.Seat).filter(models.Seat.id == seat_id).first()
    if seat is None:
        return False, None
    schedule_id = seat.schedule_id

    freed = (
        db.query(models.Seat)
        .filter(
            models.Seat.id == seat_id,
            models.Seat.held_by == user_id,
            models.Seat.status == "HELD",
        )
        .update(
            {"status": "AVAILABLE", "held_by": None, "hold_expires_at": None},
            synchronize_session=False,
        )
    )
    db.commit()
    return bool(freed), schedule_id
