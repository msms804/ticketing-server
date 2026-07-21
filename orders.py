"""주문/결제 로직 — 멱등 + 원자적 확정.

핵심 두 가지:
1) 멱등(Idempotency-Key): 타임아웃 재요청 시 중복 결제 없이 원래 결과 반환.
   (user_id, idempotency_key) 복합 unique가 DB 레벨 방어선.
2) 원자적 확정: HELD -> SOLD를 조건부 UPDATE로(앱단 if 체크 금지, 레이스 방지).

결제 검증은 verify_payment 하나로 격리한다(포트원 대비 seam). 주문 코어는
결제 방식을 몰라야 하며, 나중에 포트원을 붙일 때 그 함수 body만 교체한다.
SQLAlchemy로 작성해 SQLite/Postgres 양쪽 이식 가능하다.
"""

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
from config import PAYMENT_MODE, PORTONE_API_SECRET
from database import utcnow


def verify_payment(payment: dict, expected_price: int) -> bool:
    """결제를 검증한다(결제 게이트웨이 seam). fail-closed로 동작한다.

    PAYMENT_MODE로 동작이 갈린다:
    - "mock": 개발/데모용. 무조건 성공(실제 청구 없음).
    - "portone": payment.token으로 포트원 API를 조회해 결제 완료 상태이고 실결제
      금액이 expected_price와 일치하는지 서버가 직접 확인한다(클라 값 불신).

    설정 누락이 "전부 통과"로 이어지지 않도록, portone 모드인데 시크릿이 없거나
    알 수 없는 모드면 통과시키지 않고 예외를 던진다(fail-closed).

    주의(포트원 구현 시): 결제 성공 후 좌석 확정이 실패하면(hold 만료 등) 돈만
    빠지고 좌석이 없는 상태가 되므로, 확정 실패 시 자동 환불(보상) 로직을 함께
    도입해야 한다.

    Args:
        payment: 결제 정보(provider, token 등).
        expected_price: 서버가 기대하는 결제 금액(좌석 가격).

    Returns:
        검증 통과면 True, 실패면 False.

    Raises:
        RuntimeError: portone 모드인데 시크릿이 없거나, 알 수 없는 결제 모드일 때.
    """
    if PAYMENT_MODE == "mock":
        return True

    if PAYMENT_MODE == "portone":
        if not PORTONE_API_SECRET:
            raise RuntimeError("PAYMENT_MODE=portone인데 PORTONE_API_SECRET이 없음")
        # TODO(포트원 연동): payment["token"]으로 포트원 API 조회 →
        #   결제 상태 완료 + 금액 == expected_price 확인 후 True/False 반환.
        raise RuntimeError("portone 결제 검증이 아직 구현되지 않음")

    raise RuntimeError(f"알 수 없는 PAYMENT_MODE: {PAYMENT_MODE!r}")


def _find_existing_order(db: Session, user_id: int, idempotency_key: str) -> models.Order | None:
    """같은 유저·같은 멱등키의 기존 주문을 찾는다.

    Args:
        db: DB 세션.
        user_id: 유저 PK.
        idempotency_key: 멱등키.

    Returns:
        기존 주문이 있으면 Order, 없으면 None.
    """
    return (
        db.query(models.Order)
        .filter(
            models.Order.user_id == user_id,
            models.Order.idempotency_key == idempotency_key,
        )
        .first()
    )


def create_order(
    db: Session,
    user_id: int,
    hold_id: int,
    payment: dict,
    idempotency_key: str,
) -> tuple[models.Order, models.Seat, bool]:
    """선점한 좌석을 결제 확정한다. 멱등하며 좌석 확정은 원자적이다.

    Args:
        db: DB 세션.
        user_id: 주문 유저 PK(토큰에서 확인된 값).
        hold_id: 확정할 hold PK(= seat_id).
        payment: 결제 정보(provider, token 등).
        idempotency_key: 멱등키(헤더 Idempotency-Key).

    Returns:
        (order, seat, newly_created) 튜플. newly_created가 True면 이번에 새로
        확정된 주문(SSE 발행 필요), False면 멱등 재요청으로 반환된 기존 주문.

    Raises:
        HTTPException: 좌석이 없으면 404, 결제 검증 실패면 402,
            선점이 만료됐거나 본인 HELD가 아니면 409.
    """
    now = utcnow()
    seat_id = hold_id

    # 1) 멱등 fast-path: 같은 키로 이미 확정된 주문이 있으면 그대로 반환
    existing = _find_existing_order(db, user_id, idempotency_key)
    if existing is not None:
        seat = db.query(models.Seat).filter(models.Seat.id == existing.seat_id).first()
        return existing, seat, False

    # 2) 대상 좌석 조회 (가격 확보)
    seat = db.query(models.Seat).filter(models.Seat.id == seat_id).first()
    if seat is None:
        raise HTTPException(status_code=404, detail="Seat not found")

    # 3) 결제 검증 (seam)
    if not verify_payment(payment, seat.price):
        raise HTTPException(status_code=402, detail="Payment failed")

    # 4) 멱등 선점: 주문을 먼저 INSERT(flush)해 unique 제약으로 자리를 잡는다.
    #    동시 같은 키 요청은 여기서 IntegrityError → 기존 주문을 반환(200).
    order = models.Order(
        user_id=user_id,
        seat_id=seat_id,
        schedule_id=seat.schedule_id,
        price=seat.price,
        status="PAID",
        paid_at=now,
        idempotency_key=idempotency_key,
    )
    db.add(order)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = _find_existing_order(db, user_id, idempotency_key)
        seat = db.query(models.Seat).filter(models.Seat.id == seat_id).first()
        return existing, seat, False

    # 5) 원자적 확정 — 내 유효 HELD일 때만 SOLD. 0행이면 만료/내 것 아님.
    #    실패 시 rollback으로 위 주문 INSERT까지 함께 취소(고아 주문 방지).
    won = (
        db.query(models.Seat)
        .filter(
            models.Seat.id == seat_id,
            models.Seat.status == "HELD",
            models.Seat.held_by == user_id,
            models.Seat.hold_expires_at > now,
        )
        .update({"status": "SOLD"}, synchronize_session=False)
    )
    if won == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="Hold expired")

    db.commit()
    db.refresh(order)
    return order, seat, True
