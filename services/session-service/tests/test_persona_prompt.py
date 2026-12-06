"""The persona's rules for the safe space and for money talk. The persona is fixed text, so these
check its wording: the model's replies are not run here.

Synthetic data only (persona "Noa")."""

from app.agent.prompts import PERSONA


def test_the_persona_asks_for_a_safe_space_in_every_reply_worded_freely():
    # The break it would catch: replies that never tell the user this is a safe space, or a single
    # fixed phrase repeated in every reply.
    assert "In every reply where it fits naturally, convey that this is a safe space" in PERSONA
    assert "never use one fixed phrase" in PERSONA


def test_the_persona_never_mentions_minutes_budget_payment_or_premium():
    # The break it would catch: a reply that sells, such as "upgrade to Premium for more minutes".
    # The app shows time and plans; the persona does not.
    assert "Never mention minutes, the budget, payment or Premium" in PERSONA
