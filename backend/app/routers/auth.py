from collections import deque
from datetime import datetime, timedelta, timezone
from math import ceil
from threading import Lock
from time import monotonic
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.dependencies import (
    get_current_user,
    get_user_permission_codes,
    require_permission,
)

from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.models import AuthSession, User
from app.database import get_db
from app.services.auth_service import (
    generate_session_token,
    hash_session_token,
    verify_password,
)


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
)


SESSION_TIMEOUT_MINUTES = 30
LOGIN_ATTEMPT_LIMIT = 10
LOGIN_ATTEMPT_WINDOW_SECONDS = 15 * 60
security = HTTPBearer()


class LoginAttemptLimiter:
    def __init__(
        self,
        max_attempts: int = LOGIN_ATTEMPT_LIMIT,
        window_seconds: int = LOGIN_ATTEMPT_WINDOW_SECONDS,
        clock: Callable[[], float] = monotonic,
    ):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.clock = clock
        self._attempts: dict[str, deque[float]] = {}
        self._lock = Lock()
        self._next_prune = 0.0

    def check_and_record(self, email: str) -> int | None:
        key = email.casefold()
        now = self.clock()
        with self._lock:
            if now >= self._next_prune:
                expired = [
                    account
                    for account, timestamps in self._attempts.items()
                    if not timestamps
                    or now - timestamps[-1] >= self.window_seconds
                ]
                for account in expired:
                    del self._attempts[account]
                self._next_prune = now + min(self.window_seconds, 60)

            timestamps = self._attempts.setdefault(key, deque())
            while timestamps and now - timestamps[0] >= self.window_seconds:
                timestamps.popleft()

            if len(timestamps) >= self.max_attempts:
                return max(1, ceil(self.window_seconds - (now - timestamps[0])))

            timestamps.append(now)
            return None

    def clear(self, email: str) -> None:
        with self._lock:
            self._attempts.pop(email.casefold(), None)


_login_attempt_limiter = LoginAttemptLimiter()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    message: str
    user_id: str
    user_code: str
    full_name: str
    session_token: str


@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    retry_after = _login_attempt_limiter.check_and_record(request.email)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = (
        db.query(User)
        .filter(User.email == request.email.lower())
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if user.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is not active.",
        )

    if not verify_password(
        request.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=SESSION_TIMEOUT_MINUTES)

    session_token = generate_session_token()
    token_hash = hash_session_token(session_token)

    auth_session = AuthSession(
        user_id=user.id,
        token_hash=token_hash,
        last_activity_at=now,
        expires_at=expires_at,
    )

    user.last_login_at = now

    db.add(auth_session)
    db.commit()
    _login_attempt_limiter.clear(request.email)

    return LoginResponse(
        message="Login successful.",
        user_id=str(user.id),
        user_code=user.user_code,
        full_name=user.full_name,
        session_token=session_token,
    )

@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    permissions = get_user_permission_codes(current_user, db)

    return {
        "user_id": str(current_user.id),
        "user_code": current_user.user_code,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "status": current_user.status,
        "permissions": sorted(permissions),
    }


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    token = credentials.credentials

    token_hash = hash_session_token(token)

    auth_session = (
        db.query(AuthSession)
        .filter(AuthSession.token_hash == token_hash)
        .first()
    )

    if auth_session and auth_session.revoked_at is None:
        auth_session.revoked_at = datetime.now(timezone.utc)
        db.commit()

    return {
        "message": "Logout successful."
    }

@router.get("/rbac-test")
def rbac_test(
    current_user: User = Depends(
        require_permission("audit.view")
    ),
):
    return {
        "message": "RBAC authorization successful.",
        "user_code": current_user.user_code,
        "required_permission": "audit.view",
    }

