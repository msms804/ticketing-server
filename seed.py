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

from dotenv import load_dotenv

# .env 로드(예: DATABASE_URL로 Postgres에 시드). 로컬 모듈 import보다 먼저.
load_dotenv()

from database import Base, SessionLocal, engine, utcnow
from models import Concert, Schedule, Seat
from seatmap import COLS, generate_seats

# 데모용: 오픈을 실행 시점 +2분 뒤로 (카운트다운 → 오픈 흐름 확인)
OPEN_DELAY = timedelta(minutes=2)

# 다중 콘서트 + 회차
CONCERTS = [
    {
        "concert": {
            "title": "BOYNEXTDOOR TOUR 'KNOCK ON Vol.2' IN BUSAN",
            "artist": "BOYNEXTDOOR",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/boynextdoor%20knockon%20in%20busan.gif",
            "venue": "부산 사직실내체육관",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-07-31", "time": "19:00"},
            {"date": "2026-08-01", "time": "18:00"},
            {"date": "2026-08-02", "time": "17:00"},
        ],
    },
    {
        "concert": {
            "title": "NCT DREAM 10TH ANNIVERSARY PARTY",
            "artist": "NCT DREAM",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/NCT%20DREAM%2010TH%20ANNIVERSARY%20PARTY.gif",
            "venue": "인스파이어 아레나",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-22", "time": "17:00"},
            {"date": "2026-08-23", "time": "16:00"},
        ],
    },
    {
        "concert": {
            "title": "ITZY The 5th Fan Meeting",
            "artist": "ITZY",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/ITZY%20The%205th%20Fan%20Meeting.gif",
            "venue": "올림픽공원 올림픽홀",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-08", "time": "18:00"},
            {"date": "2026-08-09", "time": "17:00"},
        ],
    },
    {
        "concert": {
            "title": "찰리 푸스 내한공연",
            "artist": "Charlie Puth",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/charlieputh.gif",
            "venue": "고양종합운동장 주경기장",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-10-11", "time": "19:00"},
        ],
    },
    {
        "concert": {
            "title": "2026-27 BABYMONSTER WORLD TOUR [춤 (CHOOM)] IN SEOUL",
            "artist": "BABYMONSTER",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/babymonster%20choom%20in%20seoul.gif",
            "venue": "잠실실내체육관",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-06-26", "time": "20:00"},
            {"date": "2026-06-27", "time": "18:00"},
            {"date": "2026-06-28", "time": "17:00"},
        ],
    },
]


def seed() -> None:
    """프론트 mock을 DB에 심는다. 모든 테이블을 초기화하고 새로 삽입한다.

    콘서트 N개 + 각 회차들 + 회차당 100석을 생성하고, open_at을 실행 시점
    +OPEN_DELAY로 새로 설정한다. 재실행하면 모든 테이블을 drop 후 재생성해
    항상 깨끗한 상태로 다시 심는다(SQLite/Postgres 모두 id·시퀀스 초기화).
    결과 요약을 표준출력에 인쇄한다.
    """
    # 깨끗한 재시드: 전체 drop 후 재생성. Postgres SERIAL 시퀀스까지 리셋된다.
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        total_concerts = 0
        total_schedules = 0
        total_seats = 0

        for concert_data in CONCERTS:
            concert = Concert(open_at=utcnow() + OPEN_DELAY, **concert_data["concert"])
            db.add(concert)
            db.flush()  # concert.id 확보
            total_concerts += 1

            for s in concert_data["schedules"]:
                schedule = Schedule(concert_id=concert.id, **s)
                db.add(schedule)
                db.flush()  # schedule.id 확보
                total_schedules += 1

                seats = [Seat(schedule_id=schedule.id, **seat) for seat in generate_seats()]
                db.add_all(seats)
                total_seats += len(seats)

        db.commit()

        print("시드 완료")
        print(f"   콘서트: {total_concerts}개")
        print(f"   회차: {total_schedules}개")
        print(f"   좌석: 총 {total_seats}석")
        print(f"   open_at: {utcnow().isoformat()}Z + {OPEN_DELAY}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
