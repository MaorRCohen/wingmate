"""HTTP routes. Account rules: app.service. Budget rules: app.budget. Cookies: app.auth."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.auth import CurrentUser, clear_session_cookie, set_session_cookie
from app.budget import (
    WEEK_BUDGET_MINUTES,
    Budget,
    PartNotActive,
    PartNotFound,
    WeekExhausted,
)
from app.clock import Clock
from app.deps import SessionDep
from app.safety.crisis import CrisisService
from app.schemas import (
    BudgetOut,
    CheckInIn,
    CheckInOut,
    LoginIn,
    MeOut,
    PartOut,
    SignupIn,
    TermsOut,
)
from app.service import AccountService, EmailTaken, TooYoung
from app.terms import TERMS_TEXT, TERMS_VERSION

router = APIRouter()


def _clock(request: Request) -> Clock:
    return request.app.state.clock


def _budget(request: Request, session: Session) -> Budget:
    state = request.app.state
    return Budget(session, state.clock, state.settings, state.insight)


def _crisis(request: Request, session: Session) -> CrisisService:
    settings = request.app.state.settings
    return CrisisService(session, _clock(request), settings, _budget(request, session))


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


@router.get("/budget", response_model=BudgetOut, tags=["budget"])
def get_budget(request: Request, user: CurrentUser, session: SessionDep) -> BudgetOut:
    status = _budget(request, session).status(user)
    return BudgetOut(
        minutes_left=status.minutes_left,
        next_reset_at=status.next_reset_at,
        active_part_id=status.active_part.id if status.active_part else None,
        week_closed=status.week_closed,
    )


@router.post("/parts", status_code=201, response_model=PartOut, tags=["parts"])
def start_part(
    request: Request, response: Response, user: CurrentUser, session: SessionDep
) -> PartOut:
    try:
        part, created = _budget(request, session).start_or_get_part(user)
    except WeekExhausted as exc:
        raise HTTPException(
            status_code=409,
            detail=(
                f"This week's {WEEK_BUDGET_MINUTES} minutes are used up. "
                f"The next week starts at {exc.next_reset_at.isoformat()}"
            ),
        ) from exc
    if not created:
        response.status_code = 200  # the week's active part already existed
    return PartOut.model_validate(part)


@router.post("/parts/{part_id}/pause", response_model=PartOut, tags=["parts"])
def pause_part(
    part_id: uuid.UUID, request: Request, user: CurrentUser, session: SessionDep
) -> PartOut:
    try:
        part = _budget(request, session).pause(user, part_id)
    except PartNotFound as exc:
        raise HTTPException(status_code=404, detail="Part not found") from exc
    except PartNotActive as exc:
        raise HTTPException(status_code=409, detail="This part is already closed") from exc
    return PartOut.model_validate(part)


@router.post("/safety/check-in", response_model=CheckInOut, tags=["safety"])
def check_in(
    payload: CheckInIn, request: Request, user: CurrentUser, session: SessionDep
) -> CheckInOut:
    try:
        result = _crisis(request, session).check_in(user, payload.part_id, payload.score)
    except PartNotFound as exc:
        raise HTTPException(status_code=404, detail="Part not found") from exc
    except PartNotActive as exc:
        raise HTTPException(status_code=409, detail="This part is not active") from exc
    return CheckInOut(band=result.band, message=result.message)
