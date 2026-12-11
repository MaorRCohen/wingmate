"""HTTP routes. Account rules: app.service. Budget rules: app.budget. Cookies: app.auth."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from sqlalchemy.orm import Session
from wingmate_common import ApiError, error_responses

from app.auth import CurrentUser, WritableUser, clear_session_cookie, set_session_cookie
from app.budget import (
    WEEK_BUDGET_MINUTES,
    Budget,
    PartInCrisis,
    PartNotActive,
    PartNotFound,
    WeekExhausted,
)
from app.agent.graph import ModelBusy
from app.chat import MODEL_BUSY_MESSAGE, TOO_SLOW_MESSAGE, ChatService, ChatTooSlow
from app.clock import Clock
from app.deletion import (
    RETRY_MESSAGE,
    AccountDeletion,
    DeletionUnavailable,
    WrongPassword,
)
from app.deps import SessionDep
from app.history import HistoryService, HistoryUnavailable, WeekNotFound
from app.insight_client import InsightUnavailable
from app.journey import journey_for
from app.knowledge_client import KnowledgeUnavailable
from app.progress import status_for
from app.memories import Memory, MemoryService, MemoryUnavailable
from app.safety.crisis import CrisisService
from app.schemas import (
    AccountDeleteIn,
    BudgetOut,
    EmailPreferencesIn,
    EmailPreferencesOut,
    ProgressEmailOut,
    ChatIn,
    ChatOut,
    ChatReplyOut,
    ChatStopOut,
    CheckInIn,
    CheckInOut,
    HistoryMessageOut,
    JourneyWeekOut,
    LoginIn,
    MemoryEditIn,
    MemoryOut,
    MeOut,
    PartOut,
    PreferencesIn,
    QuestionAnswerIn,
    SignupIn,
    TermsOut,
    TimeNoticeOut,
    WeekConversationOut,
    WeekSummaryOut,
)
from app.service import AccountService, EmailTaken, TooYoung
from app.terms import TERMS_TEXT, TERMS_VERSION

router = APIRouter()

PART_NOT_FOUND = "Part not found"
# The crisis conflict: the part is in crisis, and only a check-in clears it. Its own code, so a
# client can tell it from other 409s.
IN_CRISIS = "in_crisis"
CHECK_IN_REQUIRED = "check-in required"
MODEL_BUSY = "model_busy"  # the model failed on every try; nothing was written for the message


def _clock(request: Request) -> Clock:
    return request.app.state.clock


def _budget(request: Request, session: Session) -> Budget:
    state = request.app.state
    return Budget(session, state.clock, state.settings, state.insight)


def _crisis(request: Request, session: Session) -> CrisisService:
    settings = request.app.state.settings
    return CrisisService(session, _clock(request), settings, _budget(request, session))


def _chat(request: Request, session: Session) -> ChatService:
    state = request.app.state
    return ChatService(
        session=session,
        clock=state.clock,
        budget=_budget(request, session),
        crisis=_crisis(request, session),
        build_graph=state.build_graph,
        checkpointer=state.checkpointer,
        pool=state.graph_pool,
        deadline_s=state.settings.chat_deadline_s,
        insight=state.insight,
        tracing=state.tracing,
        latest_timeout_s=state.settings.insight_latest_timeout_s,
    )


def _history(request: Request, session: Session) -> HistoryService:
    state = request.app.state
    return HistoryService(
        session,
        state.graph,
        state.checkpointer,
        state.insight,
        delete_timeout_s=state.settings.delete_timeout_s,
    )


def _memories(request: Request) -> MemoryService:
    return request.app.state.memories


def _deletion(request: Request, session: Session) -> AccountDeletion:
    state = request.app.state
    return AccountDeletion(
        session=session,
        clock=state.clock,
        settings=state.settings,
        memories=state.memories,
        checkpointer=state.checkpointer,
        knowledge=state.knowledge,
        insight=state.insight,
        sleep=state.sleep,
    )


@contextmanager
def _memory_errors() -> Iterator[None]:
    try:
        yield
    except MemoryUnavailable as exc:
        raise HTTPException(status_code=503, detail="Memory is unavailable right now") from exc


def _memory_out(memory: Memory) -> MemoryOut:
    return MemoryOut.model_validate(memory, from_attributes=True)


@router.get("/terms", tags=["terms"])
def get_terms() -> TermsOut:
    return TermsOut(version=TERMS_VERSION, text=TERMS_TEXT)


@router.post("/auth/signup", status_code=201, tags=["auth"], responses=error_responses(409, 422))
def signup(payload: SignupIn, request: Request, response: Response, session: SessionDep) -> MeOut:
    service = AccountService(session, _clock(request))
    try:
        user = service.sign_up(
            payload.email,
            payload.password,
            payload.birth_date,
            payload.reminder_consent,
            payload.address_form,
            payload.display_name,
        )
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


@router.post("/auth/login", tags=["auth"], responses=error_responses(401, 422))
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


@router.get("/me", tags=["account"], responses=error_responses(401))
def me(user: CurrentUser) -> MeOut:
    return MeOut.model_validate(user)


@router.patch(
    "/me/email-preferences",
    tags=["account"],
    responses=error_responses(401, 409, 422),
)
def set_email_preferences(
    payload: EmailPreferencesIn, user: WritableUser, session: SessionDep
) -> EmailPreferencesOut:
    """Turns reminder emails on or off for the signed-in account only. Accepting the Terms never
    turns them on: only the box at signup or this request does."""
    user.reminder_consent = payload.reminders
    session.commit()
    return EmailPreferencesOut(reminders=user.reminder_consent)


@router.get(
    "/me/progress-email",
    tags=["account"],
    responses=error_responses(401),
)
def progress_email_status(
    request: Request, user: CurrentUser, session: SessionDep
) -> ProgressEmailOut:
    """Whether a progress email may be asked for now: after four talk weeks, and again after four
    more each time one was asked for. The weeks are the ones with a message sent."""
    status = status_for(session, user, request.app.state.clock())
    return ProgressEmailOut(
        eligible=status.eligible,
        weeks_with_talks=status.weeks_with_talks,
        weeks_needed=status.weeks_needed,
    )


@router.post(
    "/me/progress-email",
    status_code=202,
    tags=["account"],
    responses=error_responses(401, 409, 503),
)
def request_progress_email(request: Request, user: WritableUser, session: SessionDep) -> Response:
    """Asks for the progress email. The consent time is stored first (the address is read from it),
    then insight-service is asked to build and send the email: 202 at once, the email after that.
    409 when not yet eligible. 503 when insight-service cannot be reached; the consent is then put
    back, so the same request can be made again."""
    now = request.app.state.clock()
    if not status_for(session, user, now).eligible:
        raise HTTPException(status_code=409, detail="Not yet eligible for a progress email")
    previous = user.progress_email_consent_at
    user.progress_email_consent_at = now
    session.commit()
    try:
        request.app.state.insight.progress_email(user.id)
    except InsightUnavailable as exc:
        user.progress_email_consent_at = previous
        session.commit()
        raise HTTPException(status_code=503, detail="Please try again in a moment") from exc
    return Response(status_code=202)


@router.patch(
    "/me/preferences",
    tags=["account"],
    responses=error_responses(401, 403, 409, 422),
)
def set_preferences(
    payload: PreferencesIn, request: Request, user: WritableUser, session: SessionDep
) -> MeOut:
    """Changes the signed-in account's own address form, world and avatar. is_premium is a demo
    flag: it is set only when the server runs with DEMO_PREMIUM_TOGGLE on, and refused with 403
    otherwise. A refused request changes nothing, not even the other fields."""
    if payload.is_premium is not None and not request.app.state.settings.demo_premium_toggle:
        raise HTTPException(status_code=403, detail="Changing Premium is not available here")
    for name in payload.model_fields_set:
        setattr(user, name, getattr(payload, name))
    session.commit()
    return MeOut.model_validate(user)


@router.delete("/me", status_code=204, tags=["account"], responses=error_responses(401, 422, 503))
def delete_account(
    payload: AccountDeleteIn,
    request: Request,
    response: Response,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
) -> None:
    """Deletes the account and everything in every service. Safe to send again after a 503."""
    deletion = _deletion(request, session)
    try:
        deletion.start(user, payload.password)
        deletion.delete_elsewhere(user)
        wiped = deletion.delete_here(user)
    except WrongPassword as exc:
        raise HTTPException(status_code=401, detail="Password is incorrect") from exc
    except (DeletionUnavailable, MemoryUnavailable) as exc:
        raise HTTPException(status_code=503, detail=RETRY_MESSAGE) from exc
    background.add_task(deletion.sweep_later, wiped)  # after the response: see sweep_later
    clear_session_cookie(request, response)


@router.get("/budget", tags=["budget"], responses=error_responses(401))
def get_budget(request: Request, user: CurrentUser, session: SessionDep) -> BudgetOut:
    status = _budget(request, session).status(user)
    return BudgetOut(
        minutes_left=status.minutes_left,
        next_reset_at=status.next_reset_at,
        active_part_id=status.active_part.id if status.active_part else None,
        week_closed=status.week_closed,
        in_crisis=status.in_crisis,
        crisis_part_id=status.crisis_part_id,
    )


@router.post("/parts", status_code=201, tags=["parts"], responses=error_responses(401, 409))
def start_part(
    request: Request, response: Response, user: WritableUser, session: SessionDep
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


@router.post(
    "/parts/{part_id}/pause",
    tags=["parts"],
    responses=error_responses(401, 404, 409, 422),
)
def pause_part(
    part_id: uuid.UUID, request: Request, user: WritableUser, session: SessionDep
) -> PartOut:
    try:
        part = _budget(request, session).pause(user, part_id)
    except PartNotFound as exc:
        raise HTTPException(status_code=404, detail=PART_NOT_FOUND) from exc
    except PartInCrisis as exc:
        raise ApiError(409, IN_CRISIS, CHECK_IN_REQUIRED) from exc
    except PartNotActive as exc:
        raise HTTPException(status_code=409, detail="This part is already closed") from exc
    return PartOut.model_validate(part)


@router.post(
    "/safety/check-in",
    tags=["safety"],
    responses=error_responses(401, 404, 409, 422),
)
def check_in(
    payload: CheckInIn, request: Request, user: WritableUser, session: SessionDep
) -> CheckInOut:
    try:
        result = _crisis(request, session).check_in(user, payload.part_id, payload.score)
    except PartNotFound as exc:
        raise HTTPException(status_code=404, detail=PART_NOT_FOUND) from exc
    except PartNotActive as exc:
        raise HTTPException(status_code=409, detail="part is not active") from exc
    return CheckInOut(band=result.band, message=result.message)


@router.post(
    "/chat",
    tags=["chat"],
    responses=error_responses(401, 404, 409, 422, 503),
)
def chat(payload: ChatIn, request: Request, user: WritableUser, session: SessionDep) -> ChatOut:
    try:
        result = _chat(request, session).send(user, payload.part_id, payload.message)
    except PartNotFound as exc:
        raise HTTPException(status_code=404, detail=PART_NOT_FOUND) from exc
    except PartNotActive as exc:
        raise HTTPException(status_code=409, detail="part is not active") from exc
    except PartInCrisis as exc:
        raise ApiError(409, IN_CRISIS, CHECK_IN_REQUIRED) from exc
    except ChatTooSlow as exc:
        raise HTTPException(status_code=503, detail=TOO_SLOW_MESSAGE) from exc
    except ModelBusy as exc:
        raise ApiError(503, MODEL_BUSY, MODEL_BUSY_MESSAGE) from exc
    if result.kind == "stop":
        return ChatStopOut(text=result.text)
    return ChatReplyOut(
        text=result.text,
        show_discreet_line=result.show_discreet_line,
        minutes_left=result.minutes_left,
        week_closed=result.week_closed,
        citations=result.citations,
        week_end_message=result.week_end_message,
        time_notice=(
            None
            if result.time_notice is None
            else TimeNoticeOut(
                text=result.time_notice.text, premium_link=result.time_notice.premium_link
            )
        ),
    )


@router.get("/history/weeks", tags=["history"], responses=error_responses(401))
def list_weeks(request: Request, user: CurrentUser, session: SessionDep) -> list[WeekSummaryOut]:
    weeks = _history(request, session).weeks(user)
    return [
        WeekSummaryOut(
            week_id=week.week_id,
            starts_on=week.starts_on,
            minutes_used=week.minutes_used,
            parts=week.parts,
        )
        for week in weeks
    ]


@router.get(
    "/history/weeks/{week_id}",
    tags=["history"],
    responses=error_responses(401, 404, 422),
)
def read_week(
    week_id: uuid.UUID, request: Request, user: CurrentUser, session: SessionDep
) -> WeekConversationOut:
    try:
        messages = _history(request, session).messages(user, week_id)
    except WeekNotFound as exc:
        raise HTTPException(status_code=404, detail="Week not found") from exc
    return WeekConversationOut(
        messages=[
            HistoryMessageOut(
                role=message.role,
                text=message.text,
                created_at=message.created_at,
                citations=message.citations,
            )
            for message in messages
        ]
    )


@router.get("/journey", tags=["journey"], responses=error_responses(401))
def get_journey(request: Request, user: CurrentUser, session: SessionDep) -> list[JourneyWeekOut]:
    """The user's weeks, each with its feelings, topics and task. Never fails: see app.journey."""
    weeks = _history(request, session).weeks(user)
    return journey_for(
        weeks,
        request.app.state.insight,
        user.id,
        timeout_s=request.app.state.settings.insight_journey_timeout_s,
    )


@router.delete(
    "/history/weeks/{week_id}",
    status_code=204,
    tags=["history"],
    responses=error_responses(401, 404, 409, 422, 503),
)
def delete_week(
    week_id: uuid.UUID, request: Request, user: WritableUser, session: SessionDep
) -> None:
    """Deletes the week's conversation and its journey details. Nothing is deleted on a 503."""
    try:
        _history(request, session).delete_conversation(user, week_id)
    except WeekNotFound as exc:
        raise HTTPException(status_code=404, detail="Week not found") from exc
    except HistoryUnavailable as exc:
        raise HTTPException(status_code=503, detail=RETRY_MESSAGE) from exc


def _relay(call: Callable[..., httpx.Response], *args: object) -> Response:
    """knowledge-service's answer, with its status and body unchanged. Unreachable: 503."""
    try:
        upstream = call(*args)
    except KnowledgeUnavailable as exc:
        raise HTTPException(status_code=503, detail="Knowledge service is unavailable") from exc
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
    )


@router.get("/questionnaire", tags=["questionnaire"], responses=error_responses(401, 503))
def get_questionnaire(request: Request, user: CurrentUser) -> Response:
    # The question text comes back in the user's own address form.
    return _relay(request.app.state.knowledge.questionnaire, str(user.id), user.address_form)


@router.get("/questionnaire/questions", tags=["questionnaire"], responses=error_responses(401, 503))
def get_questions(request: Request, user: CurrentUser) -> Response:
    """All the questions in order, in the user's address form. Each says whether it is required."""
    return _relay(request.app.state.knowledge.questions, user.address_form)


@router.post(
    "/questionnaire/answers",
    tags=["questionnaire"],
    responses=error_responses(401, 409, 422, 503),
)
def save_answer(payload: QuestionAnswerIn, request: Request, user: WritableUser) -> Response:
    return _relay(
        request.app.state.knowledge.save_answer,
        str(user.id),
        payload.question_id,
        payload.text,
    )


@router.get("/memories", tags=["memories"], responses=error_responses(401, 503))
def list_memories(request: Request, user: CurrentUser) -> list[MemoryOut]:
    with _memory_errors():
        found = _memories(request).list_for(user.id)
    return [_memory_out(memory) for memory in found]


@router.patch(
    "/memories/{key}",
    tags=["memories"],
    responses=error_responses(401, 404, 409, 422, 503),
)
def edit_memory(key: str, payload: MemoryEditIn, request: Request, user: WritableUser) -> MemoryOut:
    with _memory_errors():
        memory = _memories(request).edit(user.id, key, payload.text)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return _memory_out(memory)


@router.delete(
    "/memories/{key}",
    status_code=204,
    tags=["memories"],
    responses=error_responses(401, 404, 409, 422, 503),
)
def delete_memory(key: str, request: Request, user: WritableUser) -> None:
    with _memory_errors():
        deleted = _memories(request).delete(user.id, key)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")
