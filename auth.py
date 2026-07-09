"""인증 로직 — 비밀번호 해싱, JWT 발급/검증, 현재 유저 의존성.

보호된 엔드포인트는 get_current_user를 Depends로 받아 인증을 강제한다.
비밀번호는 bcrypt 해시로만 저장하고, 세션은 JWT(Bearer)로 표현한다.
"""

from datetime import timedelta

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

import models
from config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET
from database import get_db, utcnow


def hash_password(password: str) -> str:
    """평문 비밀번호를 bcrypt 해시로 변환한다.

    Args:
        password: 평문 비밀번호.

    Returns:
        저장용 bcrypt 해시 문자열.
    """
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """평문 비밀번호가 저장된 해시와 일치하는지 검증한다.

    Args:
        password: 검증할 평문 비밀번호.
        password_hash: 저장돼 있던 bcrypt 해시.

    Returns:
        일치하면 True, 아니면 False.
    """
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_access_token(user_id: int) -> str:
    """유저 id를 담은 JWT 액세스 토큰을 발급한다.

    Args:
        user_id: 토큰 주체(sub)가 될 유저 PK.

    Returns:
        서명된 JWT 문자열.
    """
    payload = {
        "sub": str(user_id),
        "exp": utcnow() + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    authorization: str = Header(None),
    db: Session = Depends(get_db),
) -> models.User:
    """Bearer 토큰을 검증해 현재 로그인 유저를 반환하는 의존성.

    보호된 엔드포인트에서 Depends(get_current_user)로 사용한다.

    Args:
        authorization: Authorization 헤더 값("Bearer <JWT>").
        db: 요청 스코프 DB 세션(의존성 주입).

    Returns:
        인증된 User 모델.

    Raises:
        HTTPException: 토큰이 없거나/형식이 틀리거나/만료·위조됐거나
            해당 유저가 없으면 401.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = authorization[len("Bearer "):]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    user_id = payload.get("sub")
    user = db.query(models.User).filter(models.User.id == int(user_id)).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    return user
