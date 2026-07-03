# DROPIT 서버 — 작업 핸드오프

콘서트 티켓팅 서비스의 **백엔드**(FastAPI). 이 폴더는 **독립 레포**이며,
프론트엔드는 형제 폴더 `../dropit/` (Next.js, 별도 레포)에 있다.

> **먼저 읽을 것:** `../dropit/api.md` (API 계약), `../dropit/DESIGN.md` (도메인·동시성·플로우 설계).
> 이 문서는 그 요약 + 서버 관점 지시서다. 상세는 두 문서가 원본.

---

## 1. 현재 상태 (스켈레톤만 있음)
- `database.py` — SQLAlchemy 엔진/세션 (SQLite `dropit.db`), `get_db`, `utcnow`/`iso` 유틸
- `models.py` — `Concert` / `Schedule` / `Seat` (핵심 3개만. User/Order/Hold는 미구현)
- `main.py` — FastAPI 앱 + CORS(localhost:3000) + `create_all` + `/health`
- `requirements.txt` — fastapi, uvicorn, sqlalchemy

**아직 없음:** 시드 데이터, 실제 엔드포인트(concerts/seats/holds/orders/auth), SSE, 인증.

## 2. 실행법
```bash
cd server
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
# 확인: http://localhost:8000/health , /docs (Swagger)
```

## 3. ⚠️ 프론트 변경 반영 (api.md보다 우선)
프론트 좌석맵이 **좌표(x/y) 기반 → CSS 그리드**로 바뀌었다. 그래서:
- **좌석 응답에서 `x`/`y`·`venue` 빼기.** 대신 최상위에 **`columns`(정수, 그리드 열 수)** 포함
- **Seat shape** = `{ id, label, grade, price, section, status }` (status: `AVAILABLE|HELD|SOLD`)
- **1인 1좌석** — 유저는 좌석 1개만 선점/구매. 새 좌석 선점 시 이전 선점 자동 해제
- 등급: `VIP | R | S`

## 4. 구현할 엔드포인트 (프론트가 기대하는 계약, snake_case)
```
GET  /concerts                    → [{ id, title, artist, poster_url, venue, open_at, server_now, status }]
GET  /concerts/{id}               → 위 + { grades: [{grade, price}], schedules: [{id, date, time}] }
GET  /schedules/{id}/seats        → { schedule_id, server_now, columns, seats: [{id,label,grade,price,section,status}] }
POST /schedules/{id}/holds        🔒 { seat_id } → { hold_id, seat_id, expires_at, server_now } / 409 이미 점유
DELETE /holds/{hold_id}           🔒 → 204
POST /orders                      🔒 헤더 Idempotency-Key, { hold_id, payment } → { order_id, seat, status, paid_at }
GET  /me/orders                   🔒 → 내 예매 목록
POST /auth/signup, /auth/login    → { token, user }  (JWT 발급. 프론트가 localStorage 저장 후 Bearer로 첨부)
GET  /events/schedule/{id}        SSE: seat_snapshot / seat_update / open_live
```
- `status`(콘서트) = 서버시각 vs `open_at`으로 계산: `UPCOMING | LIVE | CLOSED`
- `server_now` = 응답 시점 서버 UTC (프론트 카운트다운 시계 보정용)
- 🔒 = 로그인 필요 (`Authorization: Bearer <JWT>`)

## 5. ★ 동시성 (이 프로젝트의 핵심)
oversell·중복예약 방지는 **원자적 조건부 UPDATE**로:
```sql
UPDATE seats SET status='HELD', held_by=:user, hold_expires_at=:exp
WHERE id=:seat AND status='AVAILABLE'   -- 0행이면 이미 점유됨 → 409
```
앱단 `if 체크` 금지(레이스). 동시에 2명이 같은 좌석 → DB가 한 명만 성공시켜야 함.
- **예매 세션 타이머(hold)**: 기본 7분(상수), 좌석선택~결제 전체를 덮음. 좌석 교체 시 `expires_at` 승계(연장 X).
- **결제 멱등**: `Idempotency-Key`로 중복 결제 방지 (타임아웃 재요청 시 원래 결과 반환).
- **드롭 시작(open_live)**: 서버시각이 `open_at` 넘으면 SSE로 전원 통보 (클라 시계 불신).
- 상세 시나리오·예외처리 매핑은 `../dropit/DESIGN.md` §3·§5·§6 참고.

## 6. DB
- 지금 **SQLite** (빠른 시작). 동시성 로직은 **Postgres로 이식 가능하게** 작성.
- 완성 후 **Neon(Postgres)로 스왑** 예정 — `database.py`의 URL만 교체.

## 7. 시드 데이터 (첫 작업)
**원칙: 프론트 mock을 그대로 미러링**해서 시드한다 (mock → 서버로 갈아끼워도 UI가 동일하게).
프론트 mock이 "정답지":
- `../dropit/lib/mock.ts` — 콘서트 값 (제목 "베이비몬스터 콘서트", artist, venue "LG아트센터 서울",
  grades VIP/R/S = 180,000/150,000/110,000, schedules 날짜, poster_url `/베몬콘서트.gif`)
- `../dropit/lib/mockSeats.ts` — 좌석 생성 로직 (10열×10, A~C VIP / D~G R / H~J S, 일부 SOLD 결정적 규칙)

이 둘을 보고 서버 시드로 옮기면 됨:
- 콘서트 1개 + 회차 2개 + **회차당 좌석 100석**
- `open_at`은 데모용 가까운 미래(예: now+2분)
- **포스터 이미지 주의:** 실제 파일은 프론트 `../dropit/public/베몬콘서트.gif`에 있음.
  서버는 `poster_url`로 **경로 문자열만**(`/베몬콘서트.gif`) 반환 → 프론트가 자기 public에서 서빙.
  (이미지를 서버로 옮길 필요 없음)

## 8. 권장 빌드 순서
1. **시드 + 읽기 API** (concerts, seats) → 프론트가 mock 떼고 붙을 수 있음
2. **SSE** (seat_update / open_live) → 좌석맵 실시간
3. **선점(hold) + 세션타이머 + oversell** ← 동시성 핵심
4. **인증**(로그인/JWT)
5. **주문/결제**(멱등) + 프론트 결제 페이지

## 9. 프론트 연동
- 프론트는 `../dropit/lib/api.ts`의 `NEXT_PUBLIC_API_BASE`(기본 `http://localhost:8000`)로 서버를 가리킴 → 서버 주소만 맞으면 연동됨
- 프론트의 기존 `getDrop`/`purchase`는 옛 드롭 잔재 → 콘서트 엔드포인트로 교체 필요 (연동 단계에서)

## 10. Git
이 폴더는 아직 원격 없음. GitHub에 서버용 레포 새로 만들어 연결:
```bash
git remote add origin <새 서버 레포 URL>
```
