"""시드 스크립트 — 프론트 mock을 DB에 미러링.

실행:  python seed.py   (또는  .venv/bin/python seed.py)

- 콘서트 1개 + 회차 2개 + 회차당 좌석 100석
- 좌석/등급/가격은 seatmap.py(= 프론트 mock의 정답지) 그대로
- open_at은 데모용 가까운 미래(실행 시점 + OPEN_DELAY)로 매번 새로 설정
- 재실행 시 기존 콘서트를 싹 지우고 새로 심는다(idempotent-ish, 항상 깨끗한 상태)

포스터 이미지는 서버로 옮기지 않는다. poster_url은 경로 문자열만 반환하고
실제 파일은 프론트 public(../dropit/public/베몬콘서트.gif)에서 서빙된다.
"""

from datetime import datetime, timedelta

from dotenv import load_dotenv

# .env 로드(예: DATABASE_URL로 Postgres에 시드). 로컬 모듈 import보다 먼저.
load_dotenv()

from database import Base, SessionLocal, engine, utcnow
from models import Concert, Schedule, Seat
from seatmap import COLS, generate_seats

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
    {
        "concert": {
            "title": "B1A4 15주년 단독 콘서트 〈D-day〉",
            "artist": "B1A4",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/b1a4.gif",
            "venue": "KBS아레나",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-07-31", "time": "20:00"},
            {"date": "2026-08-01", "time": "18:00"},
            {"date": "2026-08-02", "time": "16:00"},
        ],
    },
    {
        "concert": {
            "title": "2026 STAYC FAN CONCERT TOUR [STAY CLOSER]",
            "artist": "STAYC",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/stayc.gif",
            "venue": "블루스퀘어 우리WON뱅킹홀",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-22", "time": "18:00"},
            {"date": "2026-08-23", "time": "17:00"},
        ],
    },
    {
        "concert": {
            "title": "포스트 말론 내한공연",
            "artist": "Post Malone",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/postmalone.gif",
            "venue": "고양종합운동장 주경기장",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-10-02", "time": "20:00"},
        ],
    },
    {
        "concert": {
            "title": "시에나 스파이로 첫 내한공연",
            "artist": "Sienna Spiro",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/siennaspiro.gif",
            "venue": "명화라이브홀",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2027-01-07", "time": "20:00"},
        ],
    },
    {
        "concert": {
            "title": "Stray Kids World Tour 〈RUN IT SEOUL〉",
            "artist": "Stray Kids",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/straykids%20runit%20seoul.gif",
            "venue": "KSPO DOME",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-07-25", "time": "18:00"},
            {"date": "2026-07-26", "time": "17:00"},
            {"date": "2026-07-29", "time": "19:00"},
            {"date": "2026-08-01", "time": "18:00"},
            {"date": "2026-08-02", "time": "17:00"},
        ],
    },
    {
        "concert": {
            "title": "live ICON 9 : ONEWE X Dragon Pony",
            "artist": "ONEWE X Dragon Pony",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/liveicon9.gif",
            "venue": "올림픽공원 올림픽홀",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-17", "time": "18:00"},
        ],
    },
    {
        "concert": {
            "title": "2026 임영웅 콘서트 [IM HERO - THE STADIUM 2]",
            "artist": "임영웅",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/imhero.gif",
            "venue": "고양종합운동장 주경기장",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-09-04", "time": "18:30"},
            {"date": "2026-09-05", "time": "18:30"},
            {"date": "2026-09-06", "time": "18:30"},
        ],
    },
    {
        "concert": {
            "title": "2026 2PM Concert \"THE RETURN\" in INCHEON",
            "artist": "2PM",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/2pmconcert.gif",
            "venue": "인스파이어 아레나",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-08", "time": "17:00"},
            {"date": "2026-08-09", "time": "16:00"},
        ],
    },
    {
        "concert": {
            "title": "2026 mgk(머신 건 켈리) 내한공연",
            "artist": "MGK",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/mgk%20live%20in%20seoul.gif",
            "venue": "예스24 라이브홀",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-19", "time": "19:30"},
        ],
    },
    {
        "concert": {
            "title": "싸이흠뻑쇼 SUMMERSWAG2026 - 부산",
            "artist": "싸이",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/psy%20busan.gif",
            "venue": "부산아시아드 주경기장",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-15", "time": "18:00"},
            {"date": "2026-08-16", "time": "18:00"},
        ],
    },
    {
        "concert": {
            "title": "Young K Solo Tour 〈YOUNGEST〉 in INCHEON",
            "artist": "Young K",
            "poster_url": "https://nkymzhssygqmysouddyx.supabase.co/storage/v1/object/public/concertImg/young%20k%20solo%20tour.gif",
            "venue": "INSPIRE ARENA",
            "seat_columns": COLS,
        },
        "schedules": [
            {"date": "2026-08-14", "time": "19:00"},
            {"date": "2026-08-15", "time": "17:00"},
            {"date": "2026-08-16", "time": "16:00"},
        ],
    },
]


def seed() -> None:
    """Supabase에 데이터를 심는다. 모든 테이블을 초기화하고 새로 삽입한다.

    콘서트 N개 + 각 회차들 + 회차당 100석을 생성하고, open_at을 첫 공연일 30일 전으로
    설정한다. 재실행하면 모든 테이블을 drop 후 재생성한다.
    결과 요약을 표준출력에 인쇄한다.
    """
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        total_concerts = 0
        total_schedules = 0
        total_seats = 0

        for concert_data in CONCERTS:
            schedule_dates = [datetime.strptime(s["date"], "%Y-%m-%d") for s in concert_data["schedules"]]
            first_schedule = min(schedule_dates)
            open_at = first_schedule - timedelta(days=30)

            concert = Concert(open_at=open_at, **concert_data["concert"])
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
        print(f"   open_at: 첫 공연일 30일 전부터 오픈")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
