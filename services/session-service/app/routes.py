"""HTTP routes. Account rules live in app.service; cookies in app.auth."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from app.auth import CurrentUser, clear_session_cookie, set_session_cookie
from app.clock import Clock
from app.deps import SessionDep
from app.schemas import LoginIn, MeOut, SignupIn, TermsOut
from app.service import AccountService, EmailTaken, TooYoung
from app.terms import TERMS_TEXT, TERMS_VERSION

router = APIRouter()


def _clock(request: Request) -> Clock:
    return request.app.state.clock


@router.get("/terms", response_model=TermsOut, tags=["terms"])
def get_terms() -> TermsOut:
    return TermsOut(version=TERMS_VERSION, text=TERMS_TEXT)


@router.post("/auth/signup", status_code=201, response_model=MeOut, tags=["auth"])
def signup(
    payload: SignupIn, request: Request, response: Response, session: SessionDep
) -> MeOut:
    service = AccountService(session, _clock(request))
    try:
        user = service.sign_up(payload.email, payload.password, payload.birth_date)
    except TooYoung as exc:
        raise HTTPException(
            status_code=422, detail="You must be 18 or older to use Wingmate"
        ) from exc
    except EmailTaken as exc:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists"
        ) from exc
    set_session_cookie(request, response, user)
    return MeOut.model_validate(user)


@router.post("/auth/login", response_model=MeOut, tags=["auth"])
def login(payload: LoginIn, request: Request, response: Response, session: SessionDep) -> MeOut:
    user = AccountService(session, _clock(request)).authenticate(payload.email, payload.password)
    if user is None:
        # Unknown email and wrong password get the same answer.
        raise HTTPException(status_code=401, detail="Invalid email or password")
    set_session_cookie(request, response, user)
    return MeOut.model_validate(user)


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(request: Request, response: Response) -> None:
    clear_session_cookie(request, response)


@router.get("/me", response_model=MeOut, tags=["account"])
def me(user: CurrentUser) -> MeOut:
    return MeOut.model_validate(user)
