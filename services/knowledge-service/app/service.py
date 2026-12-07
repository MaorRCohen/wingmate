"""Questionnaire, answer-to-research mapping, research search and per-user deletion."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.db import Answer, AnswerFinding, CardPhrasing, Question, ResearchDoc, utc_now
from app.embeddings import EmbeddingClient

# The questions with order 1 to 5 are required (migration 004). The user may skip the rest
# after this many required answers.
REQUIRED_QUESTION_COUNT = 5
# m: masculine, f: feminine, p: plural or neutral (the default). The questionnaire's form parameter.
AddressForm = Literal["m", "f", "p"]
FINDINGS_PER_ANSWER = 3
# The personal ranking: a card the user found helpful moves up by this much, one they did not moves
# down by it. It only changes the order of the cards a search returns; see KnowledgeService.search.
PREFERENCE_BONUS = 0.04


class QuestionNotFound(Exception):
    pass


def question_text(question: Question, form: AddressForm) -> str:
    """The question's text in one address form."""
    if form == "m":
        return question.text_m
    if form == "f":
        return question.text_f
    return question.text_p


@dataclass(frozen=True)
class SearchHit:
    doc: ResearchDoc
    score: float  # cosine similarity, 1.0 = identical direction
    # The personal ranking's adjustment for this card: +PREFERENCE_BONUS, -PREFERENCE_BONUS or 0.
    # It is separate from the score, so the caller's threshold still sees the similarity alone.
    pref_bonus: float = 0.0


def preference_bonus(
    card_id: int | None, helped: Sequence[int], not_helped: Sequence[int]
) -> float:
    """The adjustment for one card. A card in both lists counts as not helped (the same rule as
    the user's preferences in insight-service). A card with no card_id gets none."""
    if card_id is None:
        return 0.0
    if card_id in not_helped:
        return -PREFERENCE_BONUS
    if card_id in helped:
        return PREFERENCE_BONUS
    return 0.0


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
        helped_cards: Sequence[int] = (),
        not_helped_cards: Sequence[int] = (),
    ) -> list[SearchHit]:
        """The k best research cards for the query, best first.

        A card's score is the better of two similarities: the query against the card's own vector,
        and the query against its best phrasing. A card matches when the query is close to its text
        or to one of the ways users talk about its topic. Only vectors made by the current embedding
        model count (ResearchDoc.embed_model). With user_id, the cards behind that user's answer
        findings are candidates as well, scored the same way, even when they are not among the k
        best. With types, only cards that share at least one of those types count. The caller
        applies its own threshold. The library is a few dozen cards, so every card is scored here.

        helped_cards and not_helped_cards are the user's own preferences (card ids). They change
        only the order. The returned set is fixed by similarity before any preference applies. Each
        returned hit carries its pref_bonus, and the list is ordered by score plus that bonus. So a
        preference never adds or removes a card; a caller's threshold on the score is unaffected.
        Without preferences the order is by score, as before.
        """
        model = self._embedder.model_id
        vector = self._embedder.embed_query(query)
        doc_distance = ResearchDoc.embedding.cosine_distance(vector)
        phrasing_distance = CardPhrasing.embedding.cosine_distance(vector)
        best_phrasing = (
            select(CardPhrasing.card_id, func.min(phrasing_distance).label("distance"))
            .where(CardPhrasing.embed_model == model)
            .group_by(CardPhrasing.card_id)
            .subquery()
        )
        base = (
            select(
                ResearchDoc,
                doc_distance.label("doc_distance"),
                best_phrasing.c.distance.label("phrasing_distance"),
            )
            .outerjoin(best_phrasing, best_phrasing.c.card_id == ResearchDoc.card_id)
            .where(ResearchDoc.embed_model == model)
        )
        if types:
            base = base.where(ResearchDoc.types.overlap(types))

        def scored(statement: Select) -> dict[int, SearchHit]:
            hits: dict[int, SearchHit] = {}
            for doc, doc_dist, phrasing_dist in self._session.execute(statement).all():
                similarities = [1.0 - float(doc_dist)]
                if phrasing_dist is not None:
                    similarities.append(1.0 - float(phrasing_dist))
                hits.setdefault(doc.id, SearchHit(doc=doc, score=max(similarities)))
            return hits

        best = sorted(scored(base).values(), key=lambda hit: hit.score, reverse=True)[:k]
        hits = {hit.doc.id: hit for hit in best}
        if user_id is not None:
            mapped = scored(
                base.join(AnswerFinding, AnswerFinding.research_doc_id == ResearchDoc.id)
                .join(Answer, AnswerFinding.answer_id == Answer.id)
                .where(Answer.user_id == user_id)
            )
            for doc_id, hit in mapped.items():
                hits.setdefault(doc_id, hit)
        returned = [
            replace(
                hit,
                pref_bonus=preference_bonus(hit.doc.card_id, helped_cards, not_helped_cards),
            )
            for hit in hits.values()
        ]
        return sorted(returned, key=lambda hit: hit.score + hit.pref_bonus, reverse=True)

    def delete_user(self, user_id: str) -> None:
        # The findings go too: answer_finding rows cascade from answer.
        self._session.execute(delete(Answer).where(Answer.user_id == user_id))
        self._session.commit()
