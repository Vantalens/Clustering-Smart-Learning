from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, insert, select, update
from sqlalchemy.exc import IntegrityError

from ..persistence.schema import auth_sessions, refresh_credentials, users

ACCESS_LIFETIME = timedelta(minutes=15)
REFRESH_LIFETIME = timedelta(days=30)
_DUMMY_HASH = "scrypt$32768$8$1$" + "00" * 16 + "$" + "00" * 64


class AuthError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class AuthPrincipal:
    user_id: UUID
    session_id: UUID
    email: str
    csrf_hash: bytes


@dataclass(frozen=True, slots=True)
class IssuedCredentials:
    user_id: UUID
    email: str
    access_token: str
    refresh_token: str
    csrf_token: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def _new_token() -> str:
    return secrets.token_urlsafe(32)


def _encode_password(password: str, salt: bytes | None = None) -> str:
    actual_salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=actual_salt, n=32768, r=8, p=1, maxmem=128 * 1024 * 1024
    )
    return "scrypt$32768$8$1$" + actual_salt.hex() + "$" + digest.hex()


def _verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = encoded.split("$")
        if scheme != "scrypt" or (int(n), int(r), int(p)) != (32768, 8, 1):
            return False
        candidate = _encode_password(password, bytes.fromhex(salt))
        return hmac.compare_digest(candidate, encoded) and len(bytes.fromhex(expected)) == 64
    except (ValueError, TypeError):
        return False


def _normalized_email(email: str) -> str:
    normalized = email.strip().casefold()
    if len(normalized) > 320 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
        raise AuthError("EMAIL_INVALID", "请输入有效邮箱地址。", 422)
    return normalized


class AuthService:
    def __init__(self, engine: Engine, public_site_url: str) -> None:
        self.engine = engine
        self.public_site_url = public_site_url.rstrip("/")

    def register(self, email: str, password: str) -> IssuedCredentials:
        normalized = _normalized_email(email)
        if (
            not 12 <= len(password) <= 128
            or not any(char.isalpha() for char in password)
            or not any(char.isdigit() for char in password)
        ):
            raise AuthError("PASSWORD_WEAK", "密码须为 12–128 位，且包含字母与数字。", 422)
        user_id = uuid4()
        try:
            with self.engine.begin() as connection:
                connection.execute(
                    insert(users).values(
                        id=user_id, email=normalized, password_hash=_encode_password(password)
                    )
                )
                issued = self._issue(connection, user_id, normalized)
        except IntegrityError as error:
            raise AuthError("EMAIL_ALREADY_REGISTERED", "该邮箱已注册。", 409) from error
        return issued

    def login(self, email: str, password: str) -> IssuedCredentials:
        normalized = _normalized_email(email)
        with self.engine.begin() as connection:
            row = connection.execute(
                select(users.c.id, users.c.email, users.c.password_hash, users.c.status).where(
                    users.c.email == normalized
                )
            ).first()
            valid = _verify_password(password, row.password_hash if row else _DUMMY_HASH)
            if row is None or not valid or row.status != "active":
                raise AuthError("AUTH_INVALID_CREDENTIALS", "邮箱或密码错误。", 401)
            return self._issue(connection, row.id, row.email)

    def _issue(self, connection, user_id: UUID, email: str) -> IssuedCredentials:
        now = _now()
        session_id = uuid4()
        access, refresh, csrf = _new_token(), _new_token(), _new_token()
        connection.execute(
            insert(auth_sessions).values(
                id=session_id,
                user_id=user_id,
                access_hash=_digest(access),
                access_expires_at=now + ACCESS_LIFETIME,
                csrf_hash=_digest(csrf),
            )
        )
        connection.execute(
            insert(refresh_credentials).values(
                id=uuid4(),
                auth_session_id=session_id,
                token_hash=_digest(refresh),
                expires_at=now + REFRESH_LIFETIME,
            )
        )
        return IssuedCredentials(user_id, email, access, refresh, csrf)

    def principal(self, access_token: str | None) -> AuthPrincipal:
        if not access_token:
            raise AuthError("AUTH_REQUIRED", "请先登录。", 401)
        with self.engine.connect() as connection:
            row = connection.execute(
                select(
                    auth_sessions.c.id,
                    auth_sessions.c.user_id,
                    auth_sessions.c.csrf_hash,
                    users.c.email,
                )
                .join(users, users.c.id == auth_sessions.c.user_id)
                .where(
                    and_(
                        auth_sessions.c.access_hash == _digest(access_token),
                        auth_sessions.c.access_expires_at > _now(),
                        auth_sessions.c.revoked_at.is_(None),
                        users.c.status == "active",
                    )
                )
            ).first()
        if row is None:
            raise AuthError("SESSION_EXPIRED", "会话已失效，请重新登录。", 401)
        return AuthPrincipal(row.user_id, row.id, row.email, row.csrf_hash)

    def validate_origin(self, origin: str | None) -> None:
        if not origin or not hmac.compare_digest(origin, self.public_site_url):
            raise AuthError("ORIGIN_FORBIDDEN", "请求来源不受允许。", 403)

    def validate_csrf(
        self, principal: AuthPrincipal, cookie_token: str | None, header_token: str | None
    ) -> None:
        if (
            not cookie_token
            or not header_token
            or not hmac.compare_digest(cookie_token, header_token)
            or not hmac.compare_digest(_digest(header_token), principal.csrf_hash)
        ):
            raise AuthError("CSRF_INVALID", "请求验证已失效，请刷新页面。", 403)

    def refresh(
        self,
        refresh_token: str | None,
        csrf_cookie: str | None,
        csrf_header: str | None,
    ) -> IssuedCredentials:
        if not refresh_token:
            raise AuthError("AUTH_REQUIRED", "缺少刷新凭据。", 401)
        replayed = False
        expired = False
        issued: IssuedCredentials | None = None
        with self.engine.begin() as connection:
            row = connection.execute(
                select(
                    refresh_credentials.c.id,
                    refresh_credentials.c.consumed_at,
                    refresh_credentials.c.expires_at,
                    auth_sessions.c.id.label("session_id"),
                    auth_sessions.c.user_id,
                    auth_sessions.c.csrf_hash,
                    auth_sessions.c.revoked_at,
                    users.c.email,
                    users.c.status,
                )
                .join(
                    auth_sessions,
                    auth_sessions.c.id == refresh_credentials.c.auth_session_id,
                )
                .join(users, users.c.id == auth_sessions.c.user_id)
                .where(refresh_credentials.c.token_hash == _digest(refresh_token))
                .with_for_update()
            ).first()
            if row is None or row.revoked_at is not None or row.status != "active":
                raise AuthError("SESSION_EXPIRED", "刷新凭据已失效。", 401)
            if row.consumed_at is not None:
                connection.execute(
                    update(auth_sessions)
                    .where(auth_sessions.c.id == row.session_id)
                    .values(revoked_at=_now())
                )
                replayed = True
            elif (
                row.expires_at.replace(tzinfo=timezone.utc)
                if row.expires_at.tzinfo is None
                else row.expires_at
            ) < _now():
                expired = True
            else:
                if (
                    not csrf_cookie
                    or not csrf_header
                    or not hmac.compare_digest(csrf_cookie, csrf_header)
                    or not hmac.compare_digest(_digest(csrf_header), row.csrf_hash)
                ):
                    raise AuthError("CSRF_INVALID", "请求验证已失效，请刷新页面。", 403)
                now = _now()
                access, refresh, csrf = _new_token(), _new_token(), _new_token()
                connection.execute(
                    update(refresh_credentials)
                    .where(refresh_credentials.c.id == row.id)
                    .values(consumed_at=now)
                )
                connection.execute(
                    update(auth_sessions)
                    .where(auth_sessions.c.id == row.session_id)
                    .values(
                        access_hash=_digest(access),
                        access_expires_at=now + ACCESS_LIFETIME,
                        csrf_hash=_digest(csrf),
                    )
                )
                connection.execute(
                    insert(refresh_credentials).values(
                        id=uuid4(),
                        auth_session_id=row.session_id,
                        token_hash=_digest(refresh),
                        expires_at=now + REFRESH_LIFETIME,
                    )
                )
                issued = IssuedCredentials(row.user_id, row.email, access, refresh, csrf)
        if replayed:
            raise AuthError("REFRESH_REPLAYED", "检测到已使用的刷新凭据，会话已撤销。", 401)
        if expired or issued is None:
            raise AuthError("SESSION_EXPIRED", "刷新凭据已过期。", 401)
        return issued

    def logout(self, principal: AuthPrincipal) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                update(auth_sessions)
                .where(auth_sessions.c.id == principal.session_id)
                .values(revoked_at=_now())
            )
