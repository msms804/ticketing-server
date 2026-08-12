import asyncio
import os
from datetime import datetime

from dotenv import load_dotenv

# .env의 환경변수를 로드한다(로컬 개발/시크릿용). 로컬 모듈 import보다 먼저 실행해
# database/config 등이 os.getenv를 읽기 전에 값이 준비되도록 한다.
load_dotenv()

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from auth import create_access_token, get_current_user, hash_password, verify_password
from database import Base, SessionLocal, engine, get_db, iso, utcnow
from events import broadcast_seat_update, bus, sse_format
from holds import acquire_hold, effective_status, release_hold
import models
from orders import create_order
from schemas import (
    ConcertDetail,
    ConcertListItem,
    GradePriceOut,
    HoldRequest,
    HoldResponse,
    LoginRequest,
    MyOrderConcert,
    MyOrderItem,
    MyOrderSchedule,
    MyOrderSeat,
    OrderRequest,
    OrderResponse,
    OrderSeatOut,
    RankingConcert,
    ScheduleOut,
    SeatOut,
    SeatsResponse,
    SignupRequest,
    TokenResponse,
    UserOut,
)
from seatmap import GRADES

# SSE 스트림 튜닝값
SSE_POLL_SECONDS = 1.0     # 큐 폴링 간격 (open_live 반응성)
SSE_KEEPALIVE_SECONDS = 30  # keepalive 코멘트 주기

# dev: 앱 시작 시 테이블 자동 생성 (시드는 seed.py에서 별도 실행)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="DROPIT API")

# 허용 오리진: 개발 기본은 localhost:3000, 배포는 CORS_ORIGINS 환경변수로 주입
#   예) CORS_ORIGINS="https://dropit.vercel.app,https://www.dropit.app"
_cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def concert_status(open_at: datetime, now: datetime) -> str:
    """서버 시각과 오픈 시각을 비교해 콘서트 상태를 계산한다.

    Args:
        open_at: 예매 오픈 시각(naive UTC).
        now: 현재 서버 시각(naive UTC).

    Returns:
        상태 문자열. 오픈 전이면 "UPCOMING", 오픈 후면 "LIVE".
        (CLOSED는 종료 시각 개념 도입 시 추가 예정 — 현재 미사용)
    """
    if now < open_at:
        return "UPCOMING"
    return "LIVE"


@app.get("/health")
def health() -> dict:
    """헬스체크. 서버 생존 여부를 반환한다.

    Returns:
        {"status": "ok"} 형태의 dict.
    """
    return {"status": "ok"}


@app.post("/auth/signup", response_model=TokenResponse)
def signup(body: SignupRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """이메일/비밀번호로 회원가입하고 JWT를 발급한다.

    Args:
        body: 가입 요청. email과 password를 가진다.
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        발급된 토큰과 유저 정보.

    Raises:
        HTTPException: 이미 가입된 이메일이면 409.
    """
    exists = db.query(models.User).filter(models.User.email == body.email).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = models.User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return TokenResponse(token=token, user=UserOut(id=user.id, email=user.email))


@app.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """이메일/비밀번호로 로그인하고 JWT를 발급한다.

    Args:
        body: 로그인 요청. email과 password를 가진다.
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        발급된 토큰과 유저 정보.

    Raises:
        HTTPException: 이메일이 없거나 비밀번호가 틀리면 401.
    """
    user = db.query(models.User).filter(models.User.email == body.email).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token(user.id)
    return TokenResponse(token=token, user=UserOut(id=user.id, email=user.email))


@app.get("/concerts/ranking", response_model=list[RankingConcert])
def get_ranking_concerts(limit: int = 10, db: Session = Depends(get_db)) -> list[RankingConcert]:
    """판매량 기준 인기 콘서트 상위 N개를 반환한다.

    Args:
        limit: 반환할 상위 개수(기본 5, 최대 20).
        db: DB 세션.

    Returns:
        판매량 DESC, open_at DESC 정렬된 콘서트 리스트(sold_count, rank 포함).
    """
    from sqlalchemy import func

    limit = min(max(1, limit), 20)
    now = utcnow()
    now_iso = iso(now)

    results = (
        db.query(
            models.Concert,
            func.count(models.Seat.id).label("sold_count")
        )
        .outerjoin(models.Schedule, models.Concert.id == models.Schedule.concert_id)
        .outerjoin(models.Seat, models.Schedule.id == models.Seat.schedule_id)
        .filter(models.Seat.status == "SOLD")
        .group_by(models.Concert.id)
        .having(func.count(models.Seat.id) >= 1)
        .options(joinedload(models.Concert.schedules))
        .order_by(func.count(models.Seat.id).desc(), models.Concert.open_at.desc())
        .limit(limit)
        .all()
    )

    ranking = []
    for rank, (concert, sold_count) in enumerate(results, start=1):
        schedules = sorted(concert.schedules, key=lambda s: s.id)
        ranking.append(
            RankingConcert(
                id=concert.id,
                title=concert.title,
                artist=concert.artist,
                poster_url=concert.poster_url,
                venue=concert.venue,
                open_at=iso(concert.open_at),
                server_now=now_iso,
                status=concert_status(concert.open_at, now),
                grades=[GradePriceOut(grade=g, price=p) for g, p in GRADES],
                schedules=[ScheduleOut(id=s.id, date=s.date, time=s.time) for s in schedules],
                sold_count=sold_count,
                rank=rank,
            )
        )

    return ranking


@app.get("/concerts", response_model=list[ConcertListItem])
def list_concerts(q: str | None = None, limit: int = 10, db: Session = Depends(get_db)) -> list[ConcertListItem]:
    """콘서트 목록을 반환한다. 검색 필터링을 지원한다.

    Args:
        q: 검색어(제목/아티스트). 있을 때만 limit 적용.
        limit: 검색 결과 개수 제한. q가 있을 때만 사용. 기본값 10, 최대 50.
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        각 콘서트의 요약 정보 리스트. status/server_now는 응답 시점에 계산된다.
    """
    now = utcnow()
    now_iso = iso(now)

    query = db.query(models.Concert)
    if q:
        q_trimmed = q.strip()
        query = query.filter(
            (models.Concert.title.ilike(f"%{q_trimmed}%")) |
            (models.Concert.artist.ilike(f"%{q_trimmed}%"))
        )
        query = query.order_by(models.Concert.title)
        limit = min(limit, 50)
        concerts = query.limit(limit).all()
    else:
        query = query.order_by(models.Concert.id)
        concerts = query.all()

    return [
        ConcertListItem(
            id=c.id,
            title=c.title,
            artist=c.artist,
            poster_url=c.poster_url,
            venue=c.venue,
            open_at=iso(c.open_at),
            server_now=now_iso,
            status=concert_status(c.open_at, now),
            schedules=[
                ScheduleOut(id=s.id, date=s.date, time=s.time)
                for s in sorted(c.schedules, key=lambda s: s.id)
            ],
        )
        for c in concerts
    ]


@app.get("/concerts/{concert_id}", response_model=ConcertDetail)
def get_concert(concert_id: int, db: Session = Depends(get_db)) -> ConcertDetail:
    """콘서트 단건 상세를 반환한다. 등급/가격과 회차 목록을 포함한다.

    Args:
        concert_id: 조회할 콘서트 PK.
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        콘서트 상세(요약 + grades + schedules).

    Raises:
        HTTPException: 콘서트가 없으면 404.
    """
    now = utcnow()
    concert = db.query(models.Concert).filter(models.Concert.id == concert_id).first()
    if concert is None:
        raise HTTPException(status_code=404, detail="Concert not found")

    schedules = sorted(concert.schedules, key=lambda s: s.id)
    return ConcertDetail(
        id=concert.id,
        title=concert.title,
        artist=concert.artist,
        poster_url=concert.poster_url,
        venue=concert.venue,
        open_at=iso(concert.open_at),
        server_now=iso(now),
        status=concert_status(concert.open_at, now),
        grades=[GradePriceOut(grade=g, price=p) for g, p in GRADES],
        schedules=[ScheduleOut(id=s.id, date=s.date, time=s.time) for s in schedules],
    )


@app.get("/schedules/{schedule_id}/seats", response_model=SeatsResponse)
def get_schedule_seats(schedule_id: int, db: Session = Depends(get_db)) -> SeatsResponse:
    """회차의 전체 좌석 + 그리드 열 수를 반환한다. 좌석 선택 화면 진입 시 1회 호출.

    Args:
        schedule_id: 조회할 회차 PK.
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        회차 좌석 응답. columns(그리드 열 수)와 seats 리스트를 포함한다.
        좌석은 {id, label, grade, price, section, status} 형태(좌표 없음).

    Raises:
        HTTPException: 회차가 없으면 404.
    """
    schedule = (
        db.query(models.Schedule).filter(models.Schedule.id == schedule_id).first()
    )
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")

    now = utcnow()
    seats = (
        db.query(models.Seat)
        .filter(models.Seat.schedule_id == schedule_id)
        .order_by(models.Seat.id)
        .all()
    )
    return SeatsResponse(
        schedule_id=schedule.id,
        server_now=iso(now),
        columns=schedule.concert.seat_columns,
        seats=[
            SeatOut(
                id=s.id,
                label=s.label,
                grade=s.grade,
                price=s.price,
                section=s.section,
                status=effective_status(s.status, s.hold_expires_at, now),
            )
            for s in seats
        ],
    )


@app.post("/schedules/{schedule_id}/holds", response_model=HoldResponse)
def create_hold(
    schedule_id: int,
    body: HoldRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HoldResponse:
    """좌석을 선점한다. 원자적 UPDATE로 oversell을 방지한다.

    성공 시 좌석을 HELD로 바꾸고 SSE로 전파한다. 전역 1인 1좌석이라 유저의
    이전 유효 좌석은 자동 해제되며 그 좌석도 함께 전파된다.

    Args:
        schedule_id: 좌석이 속한 회차 PK.
        body: 선점 요청. seat_id를 가진다.
        user: 인증된 유저(의존성).
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        발급된 hold 정보(hold_id=seat_id, seat_id, expires_at, server_now).

    Raises:
        HTTPException: 좌석이 없으면 404, 이미 점유면 409, 미인증이면 401.
    """
    result = acquire_hold(db, user.id, schedule_id, body.seat_id)

    for released_seat_id, released_schedule_id in result["released"]:
        broadcast_seat_update(released_schedule_id, released_seat_id, "AVAILABLE")
    if result["broadcast_target"]:
        broadcast_seat_update(result["schedule_id"], body.seat_id, "HELD")

    return HoldResponse(
        hold_id=body.seat_id,
        seat_id=body.seat_id,
        expires_at=iso(result["expires_at"]),
        server_now=iso(utcnow()),
    )


@app.delete("/holds/{hold_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hold(
    hold_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """선점을 해제한다. 본인이 잡은 HELD 좌석만 AVAILABLE로 되돌린다. 멱등.

    Args:
        hold_id: 해제할 hold PK(= seat_id).
        user: 인증된 유저(의존성).
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        204 No Content 응답. 실제 해제 시 SSE로 좌석 복귀를 전파한다.
    """
    released, schedule_id = release_hold(db, user.id, hold_id)
    if released:
        broadcast_seat_update(schedule_id, hold_id, "AVAILABLE")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/orders", response_model=OrderResponse)
def create_order_endpoint(
    body: OrderRequest,
    idempotency_key: str = Header(None, alias="Idempotency-Key"),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """선점한 좌석을 결제 확정한다. 멱등키로 중복 결제를 방지한다.

    Args:
        body: 주문 요청. hold_id와 payment를 가진다.
        idempotency_key: 헤더 Idempotency-Key(중복 결제 방지).
        user: 인증된 유저(의존성).
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        확정된 주문 정보(order_id, seat, status, paid_at).

    Raises:
        HTTPException: 멱등키 헤더가 없으면 400, 좌석이 없으면 404,
            결제 검증 실패면 402, 선점 만료/본인 것 아니면 409.
    """
    if not idempotency_key:
        raise HTTPException(status_code=400, detail="Idempotency-Key header required")

    order, seat, newly_created = create_order(
        db, user.id, body.hold_id, body.payment.model_dump(), idempotency_key
    )
    if newly_created:
        broadcast_seat_update(order.schedule_id, seat.id, "SOLD")

    return OrderResponse(
        order_id=order.id,
        seat=OrderSeatOut(
            id=seat.id,
            label=seat.label,
            grade=seat.grade,
            price=seat.price,
            section=seat.section,
        ),
        status=order.status,
        paid_at=iso(order.paid_at),
    )


def _build_my_order(db: Session, order: models.Order) -> MyOrderItem:
    """주문 하나를 마이페이지/영수증 모양으로 조립한다(콘서트/회차/좌석 조인).

    Args:
        db: DB 세션.
        order: 조립할 Order.

    Returns:
        콘서트/회차/좌석/공연장 정보가 담긴 MyOrderItem.
    """
    seat = db.get(models.Seat, order.seat_id)
    schedule = db.get(models.Schedule, order.schedule_id)
    concert = schedule.concert
    return MyOrderItem(
        order_id=order.id,
        concert=MyOrderConcert(title=concert.title, poster_url=concert.poster_url),
        schedule=MyOrderSchedule(date=schedule.date, time=schedule.time),
        seat=MyOrderSeat(label=seat.label, grade=seat.grade),
        venue=concert.venue,
        paid_at=iso(order.paid_at),
    )


@app.get("/orders/{order_id}", response_model=MyOrderItem)
def get_order(
    order_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MyOrderItem:
    """주문 단건 상세를 반환한다. 본인 주문만 조회 가능하다.

    Args:
        order_id: 조회할 주문 PK.
        user: 인증된 유저(의존성).
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        주문 상세(마이페이지/영수증 모양).

    Raises:
        HTTPException: 주문이 없거나 본인 것이 아니면 404.
    """
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if order is None or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    return _build_my_order(db, order)


@app.get("/me/orders", response_model=list[MyOrderItem])
def my_orders(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MyOrderItem]:
    """내 주문 목록을 최신순으로 반환한다.

    Args:
        user: 인증된 유저(의존성).
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        마이페이지 모양의 주문 리스트(최신순).
    """
    orders = (
        db.query(models.Order)
        .filter(models.Order.user_id == user.id)
        .order_by(models.Order.id.desc())
        .all()
    )
    return [_build_my_order(db, o) for o in orders]


def _seat_snapshot(schedule_id: int) -> tuple[list[dict], datetime]:
    """SSE 연결 시점의 좌석 스냅샷과 오픈 시각을 짧게 읽어 반환한다.

    요청 스코프 세션(get_db)을 오래 붙잡지 않도록 전용 세션을 열고 바로 닫는다.
    스트리밍 중에는 DB를 건드리지 않는다.

    Args:
        schedule_id: 조회할 회차 PK.

    Returns:
        (seats, open_at) 튜플. seats는 {id, status} dict 리스트,
        open_at은 콘서트 오픈 시각(naive UTC).

    Raises:
        HTTPException: 회차가 없으면 404.
    """
    db = SessionLocal()
    try:
        schedule = (
            db.query(models.Schedule).filter(models.Schedule.id == schedule_id).first()
        )
        if schedule is None:
            raise HTTPException(status_code=404, detail="Schedule not found")
        open_at = schedule.concert.open_at
        now = utcnow()
        seats = [
            {"id": s.id, "status": effective_status(s.status, s.hold_expires_at, now)}
            for s in db.query(models.Seat)
            .filter(models.Seat.schedule_id == schedule_id)
            .order_by(models.Seat.id)
            .all()
        ]
        return seats, open_at
    finally:
        db.close()


@app.get("/events/schedule/{schedule_id}")
async def stream_schedule_events(schedule_id: int) -> StreamingResponse:
    """회차 좌석 상태를 SSE로 스트리밍한다.

    연결 즉시 전체 좌석 스냅샷(seat_snapshot)을 1회 보내고, 이후 좌석 변경분
    (seat_update)을 증분 전송한다. 서버시각이 open_at을 넘으면 open_live를
    1회 통보하고, 주기적으로 keepalive 코멘트를 보낸다.

    Args:
        schedule_id: 구독할 회차 PK.

    Returns:
        text/event-stream 응답.

    Raises:
        HTTPException: 회차가 없으면 404.
    """
    snapshot, open_at = _seat_snapshot(schedule_id)

    async def event_stream():
        """구독 큐를 폴링하며 SSE 프레임을 순차 산출한다.

        Returns:
            SSE 프레임 문자열을 내는 비동기 제너레이터.
        """
        queue = bus.subscribe(schedule_id)
        open_live_sent = False
        last_keepalive = utcnow()
        try:
            yield sse_format({"type": "seat_snapshot", "seats": snapshot})
            while True:
                now = utcnow()
                if not open_live_sent and now >= open_at:
                    open_live_sent = True
                    yield sse_format({"type": "open_live"})
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=SSE_POLL_SECONDS)
                    yield sse_format(event)
                except asyncio.TimeoutError:
                    if (utcnow() - last_keepalive).total_seconds() >= SSE_KEEPALIVE_SECONDS:
                        last_keepalive = utcnow()
                        yield ": keepalive\n\n"
        finally:
            bus.unsubscribe(schedule_id, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
