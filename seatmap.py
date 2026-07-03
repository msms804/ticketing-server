"""좌석맵 / 카탈로그 단일 소스.

프론트 mock(`../dropit/lib/mock.ts`, `mockSeats.ts`)을 그대로 미러링한다.
seed.py(시드)와 읽기 API(grades 목록)가 이 모듈 하나를 공유해
"정답지"가 한 곳에만 존재하도록 한다.
"""

# 좌석 배치: 한 구역, 10열 × 10석 = 100석 (mockSeats.ts와 동일)
ROWS = 10
COLS = 10
ROW_LABELS = "ABCDEFGHIJ"

# 등급/가격 (mock.ts grades와 동일, 비싼 순)
GRADES: list[tuple[str, int]] = [
    ("VIP", 180000),
    ("R", 150000),
    ("S", 110000),
]
PRICE: dict[str, int] = dict(GRADES)


def grade_for_row(row: int) -> str:
    """행 번호로 좌석 등급을 정한다. 앞열일수록 비싼 등급(mockSeats.gradeForRow와 동일).

    Args:
        row: 0부터 시작하는 행 인덱스(0~9). 0~2 VIP, 3~6 R, 7~9 S.

    Returns:
        등급 문자열 "VIP" | "R" | "S".
    """
    if row < 3:
        return "VIP"
    if row < 7:
        return "R"
    return "S"


def generate_seats() -> list[dict]:
    """회차 1개 분량(100석)을 생성한다. mockSeats.generateSeats와 결정적으로 동일.

    status는 데모용 결정적 규칙(순번 % 9 → SOLD, % 14 → HELD)을 미러링한다.
    여기서 순번은 회차 내 1..100(프론트 mock 기준)이며 DB PK와는 무관하다.

    Returns:
        Seat 모델 컬럼에 대응하는 dict 리스트(schedule_id 제외). 각 dict는
        label, grade, price, section, status 키를 가진다.
    """
    seats: list[dict] = []
    seq = 1  # 회차 내 순번 (mock의 id 규칙과 맞추기 위함)

    for r in range(ROWS):
        for c in range(COLS):
            grade = grade_for_row(r)
            if seq % 9 == 0:
                status = "SOLD"
            elif seq % 14 == 0:
                status = "HELD"
            else:
                status = "AVAILABLE"
            seats.append(
                {
                    "label": f"{ROW_LABELS[r]}{c + 1}",  # "A1", "B5" ...
                    "grade": grade,
                    "price": PRICE[grade],
                    "section": "FLOOR",
                    "status": status,
                }
            )
            seq += 1

    return seats
