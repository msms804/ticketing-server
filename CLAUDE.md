# DROPIT 서버 — 작업 규칙

콘서트 티켓팅 백엔드(FastAPI). 상세 배경은 `HANDOFF.md` 참고.

## 코딩 컨벤션 (반드시 지킬 것)

### 이모티콘 금지
- 코드, 주석, docstring, 커밋 메시지, 그리고 채팅 답변에서도 이모티콘/이모지를 쓰지 않는다.
- 상태 표시는 텍스트로만 한다 (예: "완료", "실패", "OK").

### 함수 docstring — Google 스타일 필수
모든 함수/메서드는 아래 형식의 docstring을 단다. 구성은 세 가지:
1. 함수가 **무슨 일을 하는지** (첫 줄, 한 문장)
2. **받는 파라미터**가 무엇인지 (`Args:`)
3. **반환하는 것**이 무엇인지 (`Returns:`)

예:
```python
def hold_seat(seat_id: int, user: str) -> dict:
    """좌석을 원자적으로 선점한다.

    Args:
        seat_id: 선점할 좌석 PK.
        user: 선점을 요청한 유저 식별자.

    Returns:
        hold 정보 dict. hold_id, seat_id, expires_at 키를 가진다.
    """
```

규칙:
- 파라미터가 없으면 `Args:` 섹션은 생략한다.
- 아무것도 반환하지 않으면(`-> None`) `Returns:` 섹션은 생략한다.
- 예외를 의도적으로 던지면 `Raises:` 섹션을 추가한다.
- 타입은 docstring에 중복 기재하지 않고 **타입 힌트**로 표현한다.

## 실행
가상환경은 `.venv`. 활성화 없이 직접 실행 가능:
```bash
.venv/bin/python seed.py
.venv/bin/uvicorn main:app --reload --port 8000
```
