from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from database import Base, engine, get_db, iso, utcnow
import models
from schemas import (
    ConcertDetail,
    ConcertListItem,
    GradePriceOut,
    ScheduleOut,
    SeatOut,
    SeatsResponse,
)
from seatmap import GRADES

# dev: 앱 시작 시 테이블 자동 생성 (시드는 seed.py에서 별도 실행)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="DROPIT API")

# 프론트(Next.js :3000)에서 호출 허용
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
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


@app.get("/concerts", response_model=list[ConcertListItem])
def list_concerts(db: Session = Depends(get_db)) -> list[ConcertListItem]:
    """전체 콘서트 목록을 반환한다.

    Args:
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        각 콘서트의 요약 정보 리스트. status/server_now는 응답 시점에 계산된다.
    """
    now = utcnow()
    now_iso = iso(now)
    concerts = db.query(models.Concert).order_by(models.Concert.id).all()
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

    seats = (
        db.query(models.Seat)
        .filter(models.Seat.schedule_id == schedule_id)
        .order_by(models.Seat.id)
        .all()
    )
    return SeatsResponse(
        schedule_id=schedule.id,
        server_now=iso(utcnow()),
        columns=schedule.concert.seat_columns,
        seats=[
            SeatOut(
                id=s.id,
                label=s.label,
                grade=s.grade,
                price=s.price,
                section=s.section,
                status=s.status,
            )
            for s in seats
        ],
    )
