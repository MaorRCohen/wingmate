"""Questionnaire, answer-to-research mapping, research search and per-user deletion."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.db import Answer, AnswerFinding, Question, ResearchDoc, utc_now
from app.embeddings import EmbeddingClient

REQUIRED_QUESTION_COUNT = 10  # the user may skip the questionnaire after this many required answers
FINDINGS_PER_ANSWER = 3


class QuestionNotFound(Exception):
    pass


@dataclass(frozen=True)
class SearchHit:
    doc: ResearchDoc
    score: float  # cosine similarity, 1.0 = identical direction


@dataclass(frozen=True)
class QuestionnaireStatus:
    answered_count: int
    next_question: Question | None
    can_skip: bool


@dataclass(frozen=True)
class AnsweredQuestion:
    answer: Answer
    question: Question
    findings: list[tuple[AnswerFinding, ResearchDoc]]  # best match first


class KnowledgeService:
    def __init__(self, session: Session, embedder: EmbeddingClient) -> None:
        self._session = session
        self._embedder = embedder

    def list_questions(self) -> list[Question]:
        return list(self._session.scalars(select(Question).order_by(Question.order)))

    def save_answer(self, user_id: str, question_id: int, text: str) -> Answer:
        """Save the answer (replacing any earlier answer to the same question) and its findings."""
        if self._session.get(Question, question_id) is None:
            raise QuestionNotFound(f"Question {question_id} not found")

        hits = self.search(text, k=FINDINGS_PER_ANSWER)

        answer = self._session.scalar(
            select(Answer).where(Answer.user_id == user_id, Answer.question_id == question_id)
        )
        if answer is None:
            answer = Answer(
                user_id=user_id, question_id=question_id, text=text, answered_at=utc_now()
            )
            self._session.add(answer)
            self._session.flush()
        else:
            answer.text = text
            answer.answered_at = utc_now()
            self._session.execute(delete(AnswerFinding).where(AnswerFinding.answer_id == answer.id))
            self._session.flush()

        for hit in hits:
            self._session.add(
                AnswerFinding(
                    answer_id=answer.id, research_doc_id=hit.doc.id, finding=hit.doc.chunk_text
                )
            )
        self._session.commit()
        return answer

    def list_findings(self, answer_id: int) -> list[tuple[AnswerFinding, ResearchDoc]]:
        rows = self._session.execute(
            select(AnswerFinding, ResearchDoc)
            .join(ResearchDoc, AnswerFinding.research_doc_id == ResearchDoc.id)
            .where(AnswerFinding.answer_id == answer_id)
            .order_by(AnswerFinding.id)  # inserted in rank order, so this is best match first
        ).all()
        return [(finding, doc) for finding, doc in rows]

    def answered(self, user_id: str) -> list[AnsweredQuestion]:
        """The user's answers in question order, each with its mapped findings."""
        rows = self._session.execute(
            select(Answer, Question)
            .join(Question, Answer.question_id == Question.id)
            .where(Answer.user_id == user_id)
            .order_by(Question.order)
        ).all()
        return [
            AnsweredQuestion(
                answer=answer, question=question, findings=self.list_findings(answer.id)
            )
            for answer, question in rows
        ]

    def questionnaire(self, user_id: str) -> QuestionnaireStatus:
        answered_question_ids = select(Answer.question_id).where(Answer.user_id == user_id)
        answered_count = self._session.scalar(
            select(func.count()).select_from(Answer).where(Answer.user_id == user_id)
        )
        required_answered = self._session.scalar(
            select(func.count())
            .select_from(Answer)
            .join(Question, Answer.question_id == Question.id)
            .where(Answer.user_id == user_id, Question.is_required.is_(True))
        )
        next_question = self._session.scalar(
            select(Question)
            .where(Question.id.not_in(answered_question_ids))
            .order_by(Question.order)
            .limit(1)
        )
        return QuestionnaireStatus(
            answered_count=answered_count,
            next_question=next_question,
            can_skip=required_answered >= REQUIRED_QUESTION_COUNT,
        )

    def search(
        self,
        query: str,
        k: int,
        user_id: str | None = None,
        types: list[str] | None = None,
    ) -> list[SearchHit]:
        """The k most similar research docs, best first.

        With user_id, the docs behind that user's answer findings are candidates as well, scored
        the same way, even when they are not among the k best. The caller applies its own threshold.
        With types, only cards that share at least one of those types are candidates, on both paths.
        """
        vector = self._embedder.embed(query)
        distance = ResearchDoc.embedding.cosine_distance(vector)

        def of_types(statement: Select) -> Select:
            return statement.where(ResearchDoc.types.overlap(types)) if types else statement

        rows = self._session.execute(
            of_types(select(ResearchDoc, distance.label("distance")))
            .order_by(distance)
            .limit(k)
        ).all()
        hits = {doc.id: SearchHit(doc=doc, score=1.0 - float(dist)) for doc, dist in rows}
        if user_id is not None:
            mapped = self._session.execute(
                of_types(
                    select(ResearchDoc, distance.label("distance"))
                    .join(AnswerFinding, AnswerFinding.research_doc_id == ResearchDoc.id)
                    .join(Answer, AnswerFinding.answer_id == Answer.id)
                    .where(Answer.user_id == user_id)
                )
            ).all()
            for doc, dist in mapped:
                hits.setdefault(doc.id, SearchHit(doc=doc, score=1.0 - float(dist)))
        return sorted(hits.values(), key=lambda hit: hit.score, reverse=True)

    def delete_user(self, user_id: str) -> None:
        # The findings go too: answer_finding rows cascade from answer.
        self._session.execute(delete(Answer).where(Answer.user_id == user_id))
        self._session.commit()
