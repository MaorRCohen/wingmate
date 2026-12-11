from fastapi.testclient import TestClient

# The exact text the product owner approved, in Hebrew: the translation of the English text under
# version 2026-12-11. One blank line separates the four blocks; the lines inside a block are the
# mockup's lines. Changing it means a new TERMS_VERSION.
APPROVED_TERMS_TEXT = (
    "Wingmate מיועד רק לבני ובנות 18 ומעלה\n"
    "ביצירת חשבון אתם מאשרים שאתם בני 18 לפחות, ושתאריך הלידה שהזנתם נכון\n"
    "מי שמוסרים מידע לא נכון על הגיל אחראים לכך, "
    "ו-Wingmate לא אחראי לשימוש בשירות בניגוד לדרישה הזו\n"
    "אם יתברר לנו שחשבון שייך למי שמתחת לגיל 18, נסגור אותו ונמחק את המידע שלו\n"
    "\n"
    "תזכורות במייל הן רשות, ונפרדות מההסכמה לתנאים האלה\n"
    "אם סימנתם את התיבה, נוכל לשלוח לכם תזכורות במייל\n"
    "אפשר לכבות אותן בכל רגע בהגדרות\n"
    "\n"
    "מיילים על ההתקדמות נפרדים: נשלחים רק אם ביקשתם אותם, אחרי ארבעה שבועות של שיחות, "
    "ואחר כך שוב אחרי ארבעה שבועות נוספים\n"
    "מייל התקדמות נשלח מיד לכתובת שלכם, ועשוי לכלול מידע אישי מהשיחות שלכם\n"
    "\n"
    "מודלי החיות התלת־ממדיים: Poly by Google, ברישיון CC-BY 3.0, דרך poly.pizza"
)


def test_terms_are_public_and_return_the_version_and_exact_text(client: TestClient):
    response = client.get("/terms")

    assert response.status_code == 200
    assert response.json() == {"version": "2026-12-11", "text": APPROVED_TERMS_TEXT}


def test_terms_are_hebrew_with_three_blocks_and_no_trailing_period(client: TestClient):
    text = client.get("/terms").json()["text"]

    blocks = text.split("\n\n")
    assert len(blocks) == 4
    for line in text.split("\n"):
        if line == "":
            continue
        assert not line.endswith("."), line
    # The Hebrew letters come first in most lines: the page is read right to left.
    assert all(any("֐" <= char <= "׿" for char in line) for line in text.split("\n") if line)
