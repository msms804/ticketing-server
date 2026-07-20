# DROPIT 배포 가이드 (1단계: Postgres + 단일 워커)

목표: 백엔드(FastAPI)를 AWS Lightsail에 올리고, 프론트(Next.js)는 Vercel에.
DB는 Postgres. SSE 실시간까지 완전 동작. **워커는 1개**(Redis는 2단계).

> Redis + 멀티 워커는 이 1단계가 성공한 뒤 후속으로. events.py만 교체.

---

## 0. 미리 준비 (대기 시간이 있는 것 — 배포 전날 걸어두기)
- [ ] Lightsail 인스턴스 생성 (Ubuntu, 최소 1GB RAM 권장) + **고정 IP 할당**
- [ ] Lightsail 방화벽: 80(HTTP), 443(HTTPS) 열기
- [ ] 매니지드 Postgres 준비 (Neon/Supabase 무료 티어 또는 Lightsail DB) → **연결 문자열 확보**
- [ ] 강한 JWT 시크릿 생성: `python -c "import secrets;print(secrets.token_urlsafe(48))"`
- [ ] 도메인 정하기 (아래 둘 중 하나):
  - **무료(추천, 데모):** nip.io — 구입/DNS/전파 불필요. 고정 IP만 있으면 됨.
    IP가 `13.125.45.67`이면 도메인은 `13.125.45.67.nip.io` (자동으로 그 IP를 가리킴).
  - **유료:** 도메인 구입 + DNS A레코드를 고정 IP로 (전파에 수분~수시간)

> ★ 왜 도메인이 필요한가: 프론트(Vercel)가 https라, 백엔드도 https여야
> EventSource(SSE)가 mixed-content 차단 없이 동작한다. 무료 HTTPS 인증서
> (Let's Encrypt)는 IP엔 안 나오고 "도메인 이름"에만 발급되므로, IP만으로는
> 안 되고 nip.io 같은 이름이 최소한 필요하다.

## 1. 서버 기본 세팅 (SSH 접속 후)
```bash
sudo apt update && sudo apt install -y python3-venv nginx
git clone <서버 레포 URL> ~/dropit-server && cd ~/dropit-server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 2. DB 초기화 (Postgres에 시드 1회)
```bash
export DATABASE_URL="postgresql+psycopg://USER:PASS@HOST:5432/DBNAME"
.venv/bin/python seed.py     # 테이블 생성 + 시드 (id 1부터)
```
> seed.py는 전체 drop 후 재생성한다. 운영 데이터가 있으면 재실행 주의.

## 3. systemd 등록 (상시 구동)
```bash
sudo cp deploy/dropit.service /etc/systemd/system/dropit.service
sudo nano /etc/systemd/system/dropit.service   # DATABASE_URL/JWT_SECRET/CORS_ORIGINS 채우기
sudo systemctl daemon-reload
sudo systemctl enable --now dropit
sudo systemctl status dropit
```
확인: `curl http://127.0.0.1:8000/health` → `{"status":"ok"}`

## 4. nginx + HTTPS
`DOMAIN`을 정한 도메인으로. nip.io면 `<고정IP>.nip.io` (예: `13.125.45.67.nip.io`).
```bash
sudo cp deploy/nginx-dropit.conf /etc/nginx/sites-available/dropit
sudo nano /etc/nginx/sites-available/dropit          # server_name 을 DOMAIN 으로
sudo ln -s /etc/nginx/sites-available/dropit /etc/nginx/sites-enabled/dropit
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
# HTTPS 발급 (nip.io는 대기 없이 바로 / 구입 도메인은 DNS 전파 확인 후)
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d DOMAIN
```
> nip.io는 IP를 즉시 가리키므로 DNS 전파를 기다릴 필요 없이 certbot이 바로 통과된다.

## 5. 프론트 (Vercel)
- [ ] Vercel에 프론트 레포 연결 → 배포
- [ ] 환경변수 `NEXT_PUBLIC_API_BASE=https://api.YOURDOMAIN.com`
- [ ] 배포된 프론트 도메인을 백엔드 `CORS_ORIGINS`에 추가 → `sudo systemctl restart dropit`

## 6. 최종 점검
- [ ] `https://DOMAIN/health` (HTTPS OK — nip.io면 `https://<IP>.nip.io/health`)
- [ ] 프론트에서 콘서트/좌석 로드
- [ ] 두 탭에서 같은 좌석 선점 → 한쪽 실패 + 다른 탭 실시간 회색(SSE)
- [ ] 결제 → SOLD 반영 + 마이페이지

---

## 배포 시 자주 막히는 곳
- **SSE 안 옴**: nginx `proxy_buffering off`(/events/) 확인. `--workers` 안 붙였는지 확인.
- **CORS 에러**: `CORS_ORIGINS`에 프론트 도메인 정확히(https, 슬래시 없이). 재시작했는지.
- **mixed content**: 프론트 https면 API도 https여야 EventSource 동작 → certbot 완료 확인.
- **502 Bad Gateway**: dropit 서비스가 죽었거나 8000 미기동 → `journalctl -u dropit -f`.
- **DB 연결 실패**: DATABASE_URL 형식(`postgresql+psycopg://`), DB 방화벽/IP 허용 확인.

## 남은 코드 TODO (배포 전 확정)
- [ ] `verify_payment`(orders.py): mock으로 배포할지, 포트원 붙일지
- [ ] 포트원 시: 결제 성공 후 좌석 확정 실패 대비 환불(보상) 로직
