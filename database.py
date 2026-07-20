import os
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 개발=SQLite(기본) / 배포=Postgres. DATABASE_URL 환경변수로 전환한다.
#   예) postgresql+psycopg://user:pass@host:5432/dbname
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dropit.db")

_is_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_engine(
    DATABASE_URL,
    # check_same_thread는 SQLite 전용. 다른 DB에는 넣지 않는다.
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    # Postgres 등은 유휴 커넥션 끊김 대비로 pre_ping 사용.
    pool_pre_ping=not _is_sqlite,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# FastAPI 의존성: 요청마다 세션 열고 닫기
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# 시간 유틸 (naive UTC로 통일)
def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime) -> str:
    return dt.isoformat() + "Z"
