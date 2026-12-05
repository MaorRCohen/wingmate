"""PLACEHOLDER questions for knowledge-service. Replace them in a later PR.

PLACEHOLDER_QUESTIONS are generic open-ended prompts, not the final questionnaire. The research
library is not here: it is the cards file (app/research_library.py).
"""

from __future__ import annotations

from typing import TypedDict

class SeedQuestion(TypedDict):
    order: int
    text: str
    depth: str


# Ordered from short, easy questions to deeper ones. The first 10 are required.
PLACEHOLDER_QUESTIONS: list[SeedQuestion] = [
    {"order": 1, "text": "What would you like me to call you?", "depth": "short"},
    {
        "order": 2,
        "text": "Where do you live now, and how long have you lived there?",
        "depth": "short",
    },
    {"order": 3, "text": "What does a typical week look like for you?", "depth": "short"},
    {"order": 4, "text": "What activities do you enjoy, even a little?", "depth": "short"},
    {"order": 5, "text": "Who do you talk to most days, if anyone?", "depth": "short"},
    {"order": 6, "text": "What brought you here today?", "depth": "short"},
    {
        "order": 7,
        "text": "Can you describe a recent moment when you felt connected to someone?",
        "depth": "short",
    },
    {
        "order": 8,
        "text": "When did you last spend time with a friend, and what did you do?",
        "depth": "short",
    },
    {"order": 9, "text": "What does a good day look like for you?", "depth": "short"},
    {"order": 10, "text": "What do you wish your days had more of?", "depth": "short"},
    {
        "order": 11,
        "text": "How would you describe your loneliness in your own words?",
        "depth": "deeper",
    },
    {
        "order": 12,
        "text": "When did you first start to feel lonely, if you can remember?",
        "depth": "deeper",
    },
    {"order": 13, "text": "What do you tell yourself when you feel most alone?", "depth": "deeper"},
    {
        "order": 14,
        "text": "What has made it harder for you to reach out to people?",
        "depth": "deeper",
    },
    {
        "order": 15,
        "text": "What would you most like to change about your relationships, and why?",
        "depth": "deeper",
    },
]
