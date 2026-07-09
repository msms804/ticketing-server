"""앱 설정값.

민감값(JWT 시크릿 등)과 튜닝 상수를 한곳에 모은다. 값은 환경변수를 우선하고,
없으면 개발용 기본값을 쓴다. 프로덕션에서는 반드시 JWT_SECRET을 환경변수로
주입한다(기본값은 공개돼 있으므로 그대로 쓰면 안 된다).
"""

import os

# JWT 서명 비밀키. 프로덕션에서는 환경변수 JWT_SECRET으로 강한 값 주입 필수.
JWT_SECRET = os.getenv("JWT_SECRET", "dev-insecure-secret-change-me")

# JWT 서명 알고리즘 (대칭키 HMAC).
JWT_ALGORITHM = "HS256"

# 액세스 토큰 유효기간(분). 데모용으로 넉넉히 24시간.
JWT_EXPIRE_MINUTES = 60 * 24
