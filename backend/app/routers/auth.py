import random
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status

from ..auth import (
    check_rate_limit,
    create_access_token,
    create_refresh_token,
    get_current_user,
    hash_password,
    issue_otp,
    log_audit,
    serialize_user,
    verify_otp_code,
    verify_password,
)
from ..database import Session, get_db
from ..models import Department, RefreshToken, User, UserRole, Worker
from ..services.notification_service import send_otp_email
from ..schemas import (
    CitizenRegisterRequest,
    LoginRequest,
    OTPLoginRequest,
    OTPLoginVerifyRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    ProfileUpdateRequest,
    RefreshRequest,
    ResendOTPRequest,
    VerifyOTPRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"], dependencies=[Depends(check_rate_limit)])


@router.post("/register")
def register_account(payload: CitizenRegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if db.query(User).filter(User.mobile_number == payload.mobile_number).first():
        raise HTTPException(status_code=400, detail="Mobile number already registered")

    dept_id = None
    if payload.role not in (UserRole.CITIZEN.value, UserRole.SUPER_ADMIN.value):
        dept_code = payload.department_code or "roads"
        dept = db.query(Department).filter(Department.code == dept_code).first()
        if not dept:
            raise HTTPException(status_code=400, detail=f"Unknown department '{dept_code}'")
        dept_id = dept.id

    raw_password = payload.password or secrets.token_urlsafe(24)

    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email.lower().strip(),
        mobile_number=payload.mobile_number.strip(),
        password_hash=hash_password(raw_password),
        role=payload.role,
        department_id=dept_id,
        city=payload.city,
        locality=payload.locality,
        preferred_language=payload.preferred_language,
        is_verified=False,
        is_approved=True,
        is_active=True,
    )
    db.add(user)
    db.flush()

    if payload.role in (UserRole.INSPECTION_OFFICER.value, UserRole.FIELD_WORKER.value) and dept_id:
        base_lat = payload.latitude if payload.latitude is not None else 17.3850
        base_lng = payload.longitude if payload.longitude is not None else 78.4867
        # Spot newly registered field staff randomly within ~1.5 km of their operational pin
        w_lat = round(base_lat + random.uniform(-0.012, 0.012), 6)
        w_lng = round(base_lng + random.uniform(-0.012, 0.012), 6)
        db.add(
            Worker(
                user_id=user.id,
                department_id=dept_id,
                employee_code=f"REG-{user.id:04d}",
                name=user.full_name,
                role_title="inspector" if payload.role == UserRole.INSPECTION_OFFICER.value else "technician",
                skills=[payload.department_code or "general"],
                is_available=True,
                current_lat=w_lat,
                current_lng=w_lng,
                is_synthetic=False,
            )
        )

    db.commit()
    db.refresh(user)

    otp_code = issue_otp(db, user.email, purpose="register")
    delivery = send_otp_email(user.email, user.full_name, otp_code, role_label=user.role, purpose="register")
    log_audit(db, user, "user_registered", "user", user.id, {"email": user.email, "role": user.role, "otp_delivery": delivery})

    resp = {
        "message": f"Registration created. OTP sent to {user.email}.",
        "email_delivery": delivery,
        "user": serialize_user(user),
    }
    if delivery != "smtp_sent":
        resp["dev_otp_preview"] = otp_code
    return resp


@router.post("/verify-otp")
def verify_registration_otp(payload: VerifyOTPRequest, db: Session = Depends(get_db)):
    target = payload.target.lower().strip()
    if not verify_otp_code(db, target, payload.code, purpose=payload.purpose):
        raise HTTPException(status_code=400, detail="Invalid or expired OTP code")
    user = db.query(User).filter((User.email == target) | (User.mobile_number == target)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_verified = True
    db.commit()
    log_audit(db, user, "otp_verified", "user", user.id)
    return {"message": "Account verified successfully", "user": serialize_user(user)}


@router.post("/resend-otp")
def resend_otp(payload: ResendOTPRequest, db: Session = Depends(get_db)):
    target = payload.target.lower().strip()
    user = db.query(User).filter((User.email == target) | (User.mobile_number == target)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    code = issue_otp(db, target, purpose=payload.purpose)
    delivery = send_otp_email(user.email, user.full_name, code, role_label=user.role, purpose=payload.purpose)
    resp = {"message": f"OTP sent to {user.email}", "email_delivery": delivery}
    if delivery != "smtp_sent":
        resp["dev_otp_preview"] = code
    return resp


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.lower().strip()
    user = db.query(User).filter((User.email == ident) | (User.mobile_number == ident)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deactivated")
    if not user.is_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Please verify your email/mobile OTP first")
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff account awaiting Municipal Super Admin approval")

    access = create_access_token(user)
    refresh = create_refresh_token(db, user)
    log_audit(db, user, "user_login", "user", user.id)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@router.post("/login-otp/request")
def request_login_otp(payload: OTPLoginRequest, db: Session = Depends(get_db)):
    ident = payload.target.lower().strip()
    user = db.query(User).filter((User.email == ident) | (User.mobile_number == ident)).first()
    if not user:
        raise HTTPException(status_code=404, detail="No account registered with this email or mobile")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account deactivated")
    code = issue_otp(db, user.email, purpose="login")
    delivery = send_otp_email(user.email, user.full_name, code, role_label=user.role, purpose="login")
    resp = {"message": f"OTP sent to {user.email}", "email_delivery": delivery}
    if delivery != "smtp_sent":
        resp["dev_otp_preview"] = code
    return resp


@router.post("/login-otp/verify")
def verify_login_otp(payload: OTPLoginVerifyRequest, db: Session = Depends(get_db)):
    ident = payload.target.lower().strip()
    user = db.query(User).filter((User.email == ident) | (User.mobile_number == ident)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    valid = verify_otp_code(db, user.email, payload.code, purpose="login") or verify_otp_code(
        db, user.email, payload.code, purpose="register"
    )
    if not valid:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
    if not user.is_active or not user.is_approved:
        raise HTTPException(status_code=403, detail="Account inactive or awaiting approval")

    if not user.is_verified:
        user.is_verified = True
        db.commit()

    access = create_access_token(user)
    refresh = create_refresh_token(db, user)
    log_audit(db, user, "user_otp_login", "user", user.id)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@router.post("/demo-login")
def demo_login(payload: OTPLoginRequest, db: Session = Depends(get_db)):
    """Passwordless quick access strictly for synthetic @qcivic.gov demo accounts in development."""
    from ..config import settings

    if settings.ENVIRONMENT != "development":
        raise HTTPException(status_code=403, detail="Demo login disabled outside development")
    ident = payload.target.lower().strip()
    user = db.query(User).filter(User.email == ident, User.is_synthetic == True).first()
    if not user or not user.email.endswith("@qcivic.gov"):
        raise HTTPException(status_code=404, detail="Demo account not found")
    access = create_access_token(user)
    refresh = create_refresh_token(db, user)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@router.post("/refresh")
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    rt = db.query(RefreshToken).filter(RefreshToken.token == payload.refresh_token, RefreshToken.revoked == False).first()
    if not rt:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    exp = rt.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Refresh token expired")
    user = db.query(User).filter(User.id == rt.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User unavailable")
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@router.post("/logout")
def logout(payload: RefreshRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rt = db.query(RefreshToken).filter(RefreshToken.token == payload.refresh_token, RefreshToken.user_id == current_user.id).first()
    if rt:
        rt.revoked = True
        db.commit()
    log_audit(db, current_user, "user_logout", "user", current_user.id)
    return {"message": "Logged out successfully"}


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    target = payload.target.lower().strip()
    user = db.query(User).filter((User.email == target) | (User.mobile_number == target)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    code = issue_otp(db, target, purpose="password_reset")
    delivery = send_otp_email(user.email, user.full_name, code, role_label=user.role, purpose="password_reset")
    resp = {"message": f"Password reset OTP sent to {user.email}", "email_delivery": delivery}
    if delivery != "smtp_sent":
        resp["dev_otp_preview"] = code
    return resp


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirmRequest, db: Session = Depends(get_db)):
    target = payload.target.lower().strip()
    if not verify_otp_code(db, target, payload.code, purpose="password_reset"):
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
    user = db.query(User).filter((User.email == target) | (User.mobile_number == target)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    log_audit(db, user, "password_reset", "user", user.id)
    return {"message": "Password updated successfully"}


@router.get("/me")
def get_profile(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)


@router.patch("/me")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.city is not None:
        current_user.city = payload.city.strip()
    if payload.locality is not None:
        current_user.locality = payload.locality.strip()
    if payload.preferred_language in ("en", "te", "hi"):
        current_user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(current_user)
    return serialize_user(current_user)
