"""시드 스크립트 — 프론트 mock을 DB에 미러링.

실행:  python seed.py   (또는  .venv/bin/python seed.py)

- 콘서트 1개 + 회차 2개 + 회차당 좌석 100석
- 좌석/등급/가격은 seatmap.py(= 프론트 mock의 정답지) 그대로
- open_at은 데모용 가까운 미래(실행 시점 + OPEN_DELAY)로 매번 새로 설정
- 재실행 시 기존 콘서트를 싹 지우고 새로 심는다(idempotent-ish, 항상 깨끗한 상태)

포스터 이미지는 서버로 옮기지 않는다. poster_url은 경로 문자열만 반환하고
실제 파일은 프론트 public(../dropit/public/베몬콘서트.gif)에서 서빙된다.
"""

from datetime import timedelta

from database import Base, SessionLocal, engine, utcnow
from models import Concert, Schedule, Seat
from seatmap import COLS, generate_seats

# 데모용: 오픈을 실행 시점 +2분 뒤로 (카운트다운 → 오픈 흐름 확인)
OPEN_DELAY = timedelta(minutes=2)

CONCERT = {
    "title": "베이비몬스터 콘서트",
    "artist": "BABYMONSTER",
    "poster_url": "/베몬콘서트.gif",
    "venue": "LG아트센터 서울",
    "seat_columns": COLS,
}

SCHEDULES = [
    {"date": "2026-07-10", "time": "19:00"},
    {"date": "2026-07-11", "time": "17:00"},
]


def seed() -> None:
    """프론트 mock을 DB에 심는다. 기존 콘서트를 지우고 새로 삽입한다.

    콘서트 1개 + 회차 2개 + 회차당 100석을 생성하고, open_at을 실행 시점
    +OPEN_DELAY로 새로 설정한다. 재실행하면 항상 깨끗한 상태로 다시 심는다.
    결과 요약을 표준출력에 인쇄한다.
    """
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 재실행 대비: 기존 콘서트 제거 (cascade로 회차·좌석까지 삭제)
        existing = db.query(Concert).all()
        if existing:
            for c in existing:
                db.delete(c)
            db.flush()

        concert = Concert(open_at=utcnow() + OPEN_DELAY, **CONCERT)
        db.add(concert)
        db.flush()  # concert.id 확보

        total_seats = 0
        for s in SCHEDULES:
            schedule = Schedule(concert_id=concert.id, **s)
            db.add(schedule)
            db.flush()  # schedule.id 확보

            seats = [Seat(schedule_id=schedule.id, **seat) for seat in generate_seats()]
            db.add_all(seats)
            total_seats += len(seats)

        db.commit()

        print("시드 완료")
        print(f"   콘서트: {concert.title} (id={concert.id})")
        print(f"   open_at: {concert.open_at.isoformat()}Z  (지금 +{OPEN_DELAY})")
        print(f"   회차: {len(SCHEDULES)}개 / 좌석: 총 {total_seats}석")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
