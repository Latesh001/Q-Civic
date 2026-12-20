import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from .config import settings
from .database import Session, get_db
from .models import AuditLog, OTPCode, RefreshToken, User, UserRole

security_scheme = HTTPBearer(auto_error=False)

# Simple sliding-window in-memory rate limiter (process-local)
_rate_buckets: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = settings.RATE_LIMIT_WINDOW_SECONDS
    limit = settings.RATE_LIMIT_REQUESTS
    bucket = [t for t in _rate_buckets[client_ip] if now - t < window]
    if len(bucket) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry shortly.",
        )
    bucket.append(now)
    _rate_buckets[client_ip] = bucket


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "department_id": user.department_id,
        "email": user.email,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def create_refresh_token(db: Session, user: User) -> str:
    token_str = secrets.token_urlsafe(48)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    rt = RefreshToken(user_id=user.id, token=token_str, expires_at=expires_at)
    db.add(rt)
    db.commit()
    return token_str


def issue_otp(db: Session, target: str, purpose: str = "register", fixed_code: Optional[str] = None) -> str:
    norm_target = target.lower().strip()
    # Invalidate any prior unused OTPs for the same target & purpose
    db.query(OTPCode).filter(
        OTPCode.target == norm_target,
        OTPCode.purpose == purpose,
        OTPCode.used == False,
    ).update({"used": True})
    code = fixed_code or f"{secrets.randbelow(900000) + 100000}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
    otp = OTPCode(target=norm_target, purpose=purpose, code=code, expires_at=expires_at)
    db.add(otp)
    db.commit()
    return code


def verify_otp_code(db: Session, target: str, code: str, purpose: str = "register") -> bool:
    now = datetime.now(timezone.utc)
    otp = (
        db.query(OTPCode)
        .filter(
            OTPCode.target == target.lower().strip(),
            OTPCode.purpose == purpose,
            OTPCode.code == code.strip(),
            OTPCode.used == False,
        )
        .order_by(OTPCode.id.desc())
        .first()
    )
    if not otp:
        return False
    exp = otp.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        return False
    otp.used = True
    db.commit()
    return True


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    payload = decode_access_token(credentials.credentials)
    user_id = int(payload["sub"])
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account pending administrator approval")
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not credentials:
        return None
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None


def require_roles(*allowed_roles: UserRole):
    allowed_values = {r.value for r in allowed_roles}

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this resource.",
            )
        return current_user

    return dependency


def log_audit(
    db: Session,
    actor: Optional[User],
    action: str,
    entity_type: str,
    entity_id: str | int,
    details: Optional[dict] = None,
) -> None:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
    )
    db.add(entry)
    db.commit()


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "mobile_number": user.mobile_number,
        "role": user.role,
        "city": user.city,
        "locality": user.locality,
        "preferred_language": user.preferred_language,
        "department_id": user.department_id,
        "is_verified": user.is_verified,
        "is_approved": user.is_approved,
        "is_active": user.is_active,
        "is_synthetic": user.is_synthetic,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
