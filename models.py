from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base, utcnow


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)   # bcrypt 해시 (평문 저장 금지)
    created_at = Column(DateTime, default=utcnow)


class Concert(Base):
    __tablename__ = "concerts"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    artist = Column(String, nullable=False)
    poster_url = Column(String, default="")
    venue = Column(String, default="")
    open_at = Column(DateTime, nullable=False)   # 예매 오픈 시각 (naive UTC)
    seat_columns = Column(Integer, default=10)   # 좌석맵 열 수 (프론트 CSS 그리드용)
    schedules = relationship("Schedule", back_populates="concert", cascade="all, delete-orphan")


class Schedule(Base):
    __tablename__ = "schedules"
    id = Column(Integer, primary_key=True, index=True)
    concert_id = Column(Integer, ForeignKey("concerts.id"))
    date = Column(String, nullable=False)   # "2026-07-10"
    time = Column(String, nullable=False)   # "19:00"
    concert = relationship("Concert", back_populates="schedules")
    seats = relationship("Seat", back_populates="schedule", cascade="all, delete-orphan")


class Seat(Base):
    __tablename__ = "seats"
    id = Column(Integer, primary_key=True, index=True)
    schedule_id = Column(Integer, ForeignKey("schedules.id"))
    label = Column(String, nullable=False)   # "A12"
    grade = Column(String, nullable=False)   # VIP / R / S
    price = Column(Integer, nullable=False)
    section = Column(String, default="FLOOR")
    status = Column(String, default="AVAILABLE")  # AVAILABLE / HELD / SOLD
    held_by = Column(Integer, nullable=True)              # 선점한 유저 id (없으면 NULL)
    hold_expires_at = Column(DateTime, nullable=True)     # 세션 타이머 만료 시각 (naive UTC)
    schedule = relationship("Schedule", back_populates="seats")


class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    seat_id = Column(Integer, ForeignKey("seats.id"), nullable=False)
    schedule_id = Column(Integer, ForeignKey("schedules.id"), nullable=False)
    price = Column(Integer, nullable=False)               # 확정 시점 좌석 가격
    status = Column(String, default="PAID")               # PAID (주문 상태)
    paid_at = Column(DateTime, default=utcnow)
    idempotency_key = Column(String, nullable=False)      # 중복 결제 방지 키
    created_at = Column(DateTime, default=utcnow)

    # 멱등: 같은 유저의 같은 키는 하나의 주문만 (동시 재요청은 여기서 IntegrityError)
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_order_user_idem_key"),
    )
