import os
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from fastapi import HTTPException, Depends
from fastapi import Header

SECRET_KEY = os.getenv("JWT_SECRET")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET 环境变量未设置")
ALGORITHM = "HS256"
EXPIRE_HOURS = 24


def create_token(staff_id: int, username: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=EXPIRE_HOURS)
    payload = {"staff_id": staff_id, "username": username, "role": role, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


def get_current_staff(authorization: str = Header(...)):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未授权")
    payload = verify_token(authorization[7:])
    if not payload:
        raise HTTPException(status_code=401, detail="token无效或已过期")
    return payload


def require_admin(current_staff: dict = Depends(get_current_staff)):
    if current_staff.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    return current_staff
