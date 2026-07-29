"""API 응답 스키마 (Pydantic).

프론트 계약(snake_case)에 맞춘 응답 모델.
"""

from pydantic import BaseModel


class GradePriceOut(BaseModel):
    grade: str  # VIP | R | S
    price: int


class ScheduleOut(BaseModel):
    id: int
    date: str  # "2026-07-10"
    time: str  # "19:00"


class ConcertListItem(BaseModel):
    id: int
    title: str
    artist: str
    poster_url: str
    venue: str
    open_at: str      # ISO 8601 UTC
    server_now: str   # 응답 시점 서버 UTC (클라 시계 보정용)
    status: str       # UPCOMING | LIVE | CLOSED
    schedules: list[ScheduleOut]   # 카드 진행기간 표시용


class ConcertDetail(ConcertListItem):
    grades: list[GradePriceOut]


class RankingConcert(ConcertDetail):
    sold_count: int
    rank: int


class SeatOut(BaseModel):
    id: int
    label: str    # "A12"
    grade: str    # VIP | R | S
    price: int
    section: str
    status: str   # AVAILABLE | HELD | SOLD


class SeatsResponse(BaseModel):
    schedule_id: int
    server_now: str
    columns: int          # 그리드 열 수 (프론트 CSS 그리드용)
    seats: list[SeatOut]


# --- 인증 ---

class SignupRequest(BaseModel):
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str


class TokenResponse(BaseModel):
    token: str
    user: UserOut


# --- 선점(hold) ---

class HoldRequest(BaseModel):
    seat_id: int


class HoldResponse(BaseModel):
    hold_id: int      # = seat_id (1인 1좌석이라 좌석당 hold 1개)
    seat_id: int
    expires_at: str   # ISO 8601 UTC (세션 타이머 만료 시각)
    server_now: str


# --- 주문/결제 ---

class PaymentInfo(BaseModel):
    provider: str                  # "mock" | "portone"
    paymentId: str | None = None   # 포트원 결제 식별자 (서버가 이걸로 조회·검증)
    token: str | None = None       # (레거시, 미사용)


class OrderRequest(BaseModel):
    hold_id: int
    payment: PaymentInfo


class OrderSeatOut(BaseModel):
    id: int
    label: str
    grade: str
    price: int
    section: str


class OrderResponse(BaseModel):
    order_id: int
    seat: OrderSeatOut
    status: str       # "PAID"
    paid_at: str      # ISO 8601 UTC


# 마이페이지/영수증용 상세 (api.md 계약 모양)

class MyOrderConcert(BaseModel):
    title: str
    poster_url: str


class MyOrderSchedule(BaseModel):
    date: str
    time: str


class MyOrderSeat(BaseModel):
    label: str
    grade: str


class MyOrderItem(BaseModel):
    order_id: int
    concert: MyOrderConcert
    schedule: MyOrderSchedule
    seat: MyOrderSeat
    venue: str
    paid_at: str      # ISO 8601 UTC
