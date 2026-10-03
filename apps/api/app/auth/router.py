from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field

from ..contracts.common import ContractModel
from .service import AuthError, AuthPrincipal, AuthService, IssuedCredentials

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class AccountCredentials(ContractModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class AccountProfile(ContractModel):
    id: UUID
    email: str


class AccountResponse(ContractModel):
    user: AccountProfile


def get_auth_service(request: Request) -> AuthService:
    service = getattr(request.app.state, "auth_service", None)
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "账号服务仅在持久化模式下可用。", 503)
    return service


def get_principal(
    request: Request, service: AuthService = Depends(get_auth_service)
) -> AuthPrincipal:
    return service.principal(request.cookies.get("csl_access"))


def require_write(
    request: Request,
    service: AuthService = Depends(get_auth_service),
    principal: AuthPrincipal = Depends(get_principal),
) -> AuthPrincipal:
    service.validate_origin(request.headers.get("origin"))
    service.validate_csrf(
        principal, request.cookies.get("csl_csrf"), request.headers.get("x-csrf-token")
    )
    return principal


def _set_cookies(response: Response, issued: IssuedCredentials, secure: bool) -> None:
    response.set_cookie(
        "csl_access",
        issued.access_token,
        max_age=15 * 60,
        path="/api/v1",
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.set_cookie(
        "csl_refresh",
        issued.refresh_token,
        max_age=30 * 24 * 60 * 60,
        path="/api/v1/auth",
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.set_cookie(
        "csl_csrf",
        issued.csrf_token,
        max_age=30 * 24 * 60 * 60,
        path="/",
        httponly=False,
        secure=secure,
        samesite="lax",
    )


def _clear_cookies(response: Response) -> None:
    response.delete_cookie("csl_access", path="/api/v1")
    response.delete_cookie("csl_refresh", path="/api/v1/auth")
    response.delete_cookie("csl_csrf", path="/")


def _profile(issued: IssuedCredentials) -> AccountResponse:
    return AccountResponse(user=AccountProfile(id=issued.user_id, email=issued.email))


@router.post("/register", response_model=AccountResponse)
def register(
    payload: AccountCredentials,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AccountResponse:
    service.validate_origin(request.headers.get("origin"))
    issued = service.register(payload.email, payload.password)
    _set_cookies(response, issued, getattr(request.app.state, "secure_cookies", True))
    return _profile(issued)


@router.post("/login", response_model=AccountResponse)
def login(
    payload: AccountCredentials,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AccountResponse:
    service.validate_origin(request.headers.get("origin"))
    issued = service.login(payload.email, payload.password)
    _set_cookies(response, issued, getattr(request.app.state, "secure_cookies", True))
    return _profile(issued)


@router.post("/refresh", response_model=AccountResponse)
def refresh(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AccountResponse:
    service.validate_origin(request.headers.get("origin"))
    issued = service.refresh(
        request.cookies.get("csl_refresh"),
        request.cookies.get("csl_csrf"),
        request.headers.get("x-csrf-token"),
    )
    _set_cookies(response, issued, getattr(request.app.state, "secure_cookies", True))
    return _profile(issued)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> dict[str, bool]:
    service.validate_origin(request.headers.get("origin"))
    try:
        principal = service.principal(request.cookies.get("csl_access"))
    except AuthError:
        _clear_cookies(response)
        return {"loggedOut": True}
    service.validate_csrf(
        principal, request.cookies.get("csl_csrf"), request.headers.get("x-csrf-token")
    )
    service.logout(principal)
    _clear_cookies(response)
    return {"loggedOut": True}


@router.get("/me", response_model=AccountResponse)
def me(principal: AuthPrincipal = Depends(get_principal)) -> AccountResponse:
    return AccountResponse(user=AccountProfile(id=principal.user_id, email=principal.email))
