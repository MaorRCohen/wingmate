"""The choices an account keeps in the UI: the address form, the world (theme) and the avatar.

The app stores each one as text in the user row (migration 004 gives the defaults). The values
here are the ones the API accepts; anything else is a 422.

The address form is how the persona addresses the user in Hebrew, and the form the questionnaire
is read in. It is set at signup and changed in settings (PATCH /me/preferences).
"""

from __future__ import annotations

from typing import Literal

AddressForm = Literal["m", "f", "p"]  # masculine, feminine, plural (the polite form)
Theme = Literal[
    "aurora",
    "holographic",
    "bioluminescent",
    "pearl_pink",
    "lilac_nebula",
    "sky_glass",
]
Avatar = Literal[
    "orb",
    "lion",
    "lioness",
    "dolphin",
    "parrot",
    "dog",
    "cat",
    "rabbit",
    "owl",
    "turtle",
    "horse",
    "penguin",
]

DEFAULT_ADDRESS_FORM: AddressForm = "p"
DEFAULT_THEME: Theme = "aurora"
DEFAULT_AVATAR: Avatar = "orb"
