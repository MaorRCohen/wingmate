"""HTTP routes. Each request gets its own database session.

Every route here needs the internal token (X-Internal-Token). /health, in wingmate_common, does not.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.db import AnswerFinding, Question, ResearchDoc
from app.schemas import (
    AnsweredOut,
    AnswerIn,
    AnswerOut,
    FindingOut,
    QuestionnaireOut,
    QuestionOut,
    ResearchChunkOut,
    SearchIn,
)
from app.service import (
    AddressForm,
    KnowledgeService,
    QuestionNotFound,
    SearchHit,
    question_text,
)
from wingmate_common.internal import require_internal_token

router = APIRouter(dependencies=[Depends(require_internal_token)])

UserId = Annotated[str, Path(min_length=1, max_length=64)]
# An unknown value is a 422 (validation_error), like any other bad query parameter.
FormParam = Annotated[
    AddressForm,
    Query(
        description="Address form of the question text: m (masculine), f (feminine), "
        "p (plural or neutral).",
    ),
]


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_service(request: Request, session: SessionDep) -> KnowledgeService:
    return KnowledgeService(session, request.app.state.embedder)


ServiceDep = Annotated[KnowledgeService, Depends(get_service)]


def _question_out(question: Question, form: AddressForm) -> QuestionOut:
    return QuestionOut(
        id=question.id,
        order=question.order,
        text=question_text(question, form),
        depth=question.depth,
        is_required=question.is_required,
    )


def _finding_out(finding: AnswerFinding, doc: ResearchDoc) -> FindingOut:
    return FindingOut(
        research_doc_id=doc.id,
        title=doc.title,
        publisher=doc.publisher,
        url=doc.url,
        evidence_level=doc.evidence_level,
        finding=finding.finding,
    )


@router.get("/questions", response_model=list[QuestionOut], tags=["questionnaire"])
def list_questions(service: ServiceDep, form: FormParam = "p") -> list[QuestionOut]:
    return [_question_out(question, form) for question in service.list_questions()]


@router.post("/answers", status_code=201, response_model=AnswerOut, tags=["questionnaire"])
def save_answer(payload: AnswerIn, service: ServiceDep) -> AnswerOut:
    try:
        answer = service.save_answer(payload.user_id, payload.question_id, payload.text)
    except QuestionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    findings = [_finding_out(finding, doc) for finding, doc in service.list_findings(answer.id)]
    return AnswerOut(
        id=answer.id,
        user_id=answer.user_id,
        question_id=answer.question_id,
        text=answer.text,
        answered_at=answer.answered_at,
        findings=findings,
    )


@router.get(
    "/users/{user_id}/questionnaire", response_model=QuestionnaireOut, tags=["questionnaire"]
)
def get_questionnaire(
    user_id: UserId, service: ServiceDep, form: FormParam = "p"
) -> QuestionnaireOut:
    status = service.questionnaire(user_id)
    next_question = _question_out(status.next_question, form) if status.next_question else None
    answers = [
        AnsweredOut(
            id=item.answer.id,
            question_id=item.question.id,
            question_text=question_text(item.question, form),
            text=item.answer.text,
            answered_at=item.answer.answered_at,
            findings=[_finding_out(finding, doc) for finding, doc in item.findings],
        )
        for item in service.answered(user_id)
    ]
    return QuestionnaireOut(
        answered_count=status.answered_count,
        next_question=next_question,
        can_skip=status.can_skip,
        answers=answers,
    )


@router.post("/research/search", response_model=list[ResearchChunkOut], tags=["research"])
def search_research(payload: SearchIn, service: ServiceDep) -> list[ResearchChunkOut]:
    hits = service.search(
        payload.query,
        payload.k,
        payload.user_id,
        payload.types,
        helped_cards=payload.helped_cards or (),
        not_helped_cards=payload.not_helped_cards or (),
    )
    return [_chunk_out(hit) for hit in hits]


def _chunk_out(hit: SearchHit) -> ResearchChunkOut:
    doc = hit.doc
    return ResearchChunkOut(
        id=doc.id,
        card_id=doc.card_id,
        title=doc.title,
        kind=doc.kind,
        publisher=doc.publisher,
        url=doc.url,
        sources=doc.sources,
        read=doc.read,
        license=doc.license,
        finding=doc.finding,
        agent_can_offer=doc.agent_can_offer,
        tags=doc.tags,
        evidence=doc.evidence,
        evidence_level=doc.evidence_level,
        study_design=doc.study_design,
        sample_size=doc.sample_size,
        n_studies=doc.n_studies,
        types=doc.types,
        mention_to_user=doc.mention_to_user,
        topic=doc.topic,
        chunk_text=doc.chunk_text,
        score=hit.score,
        pref_bonus=hit.pref_bonus,
    )


@router.delete("/users/{user_id}", status_code=204, tags=["users"])
def delete_user(user_id: UserId, service: ServiceDep) -> Response:
    service.delete_user(user_id)
    return Response(status_code=204)
