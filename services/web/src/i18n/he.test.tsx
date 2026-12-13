import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { FormProvider } from "./FormProvider";
import { useT } from "./form";
import { FORMS, he, translate, type Form, type Key } from "./he";

const KEYS = Object.keys(he) as Key[];

describe("the dictionary", () => {
  it("has the three forms for every entry, each a non-empty text", () => {
    for (const key of KEYS) {
      for (const form of FORMS) {
        expect(he[key][form], `${key}.${form}`).not.toBe("");
      }
    }
  });

  it("never ends a UI text with a period", () => {
    for (const key of KEYS) {
      for (const form of FORMS) {
        expect(he[key][form].trimEnd(), `${key}.${form}`).not.toMatch(/\.$/);
      }
    }
  });

  it("writes the same entry in the form asked for", () => {
    expect(translate("signupWelcome", "f")).toBe("ברוכה הבאה");
    expect(translate("signupWelcome", "m")).toBe("ברוך הבא");
    expect(translate("signupWelcome", "p")).toBe("ברוכים הבאים");
  });

  it("writes the journey's lead in all three forms", () => {
    expect(translate("journeyLead", "f")).toBe("כל נקודה בשביל היא שבוע שעברת, וכל דגל הוא צעד שעשית");
    expect(translate("journeyLead", "m")).toBe("כל נקודה בשביל היא שבוע שעברת, וכל דגל הוא צעד שעשית");
    expect(translate("journeyLead", "p")).toBe("כל נקודה בשביל היא שבוע שעברתם, וכל דגל הוא צעד שעשיתם");
  });

  it("fills the {name} placeholders", () => {
    expect(translate("minutesPill", "p", { minutes: 34 })).toBe("⏳ 34 דק'");
    expect(translate("minutesWeek", "p")).toBe("השבוע");
  });
});

// The texts that speak to the user and change by address form. The three forms are written out, so
// a change to any of them shows here. Plural (p) is the default, the polite form.
describe("the address forms", () => {
  it.each<[Key, string, string, string]>([
    ["skip", "דלגי", "דלג", "דלגו"],
    ["continue", "המשיכי", "המשך", "המשיכו"],
    ["signupAskForm", "איך נוח לך שאפנה אלייך?", "איך נוח לך שאפנה אליך?", "איך נוח לכם שאפנה אליכם?"],
    ["nameLabel", "איך לקרוא לך? (רשות)", "איך לקרוא לך? (רשות)", "איך לקרוא לכם? (רשות)"],
    ["loginTitle", "שמח לראות\nאותך שוב", "שמח לראות\nאותך שוב", "שמח לראות\nאתכם שוב"],
    ["newHere", "חדשה כאן?", "חדש כאן?", "חדשים כאן?"],
    ["errorGeneric", "משהו השתבש, נסי שוב", "משהו השתבש, נסה שוב", "משהו השתבש, נסו שוב"],
    ["errorNetwork", "אין חיבור לשרת, נסי שוב", "אין חיבור לשרת, נסה שוב", "אין חיבור לשרת, נסו שוב"],
    [
      "errorUnavailable",
      "השירות לא זמין כרגע, נסי שוב בעוד רגע",
      "השירות לא זמין כרגע, נסה שוב בעוד רגע",
      "השירות לא זמין כרגע, נסו שוב בעוד רגע",
    ],
    ["errorSession", "צריכה להתחבר שוב", "צריך להתחבר שוב", "צריכים להתחבר שוב"],
    ["errorValidation", "בדקי את הפרטים ונסי שוב", "בדוק את הפרטים ונסה שוב", "בדקו את הפרטים ונסו שוב"],
    ["errorAge", "נדרש לאשר שאת מעל גיל 18", "נדרש לאשר שאתה מעל גיל 18", "נדרש לאשר שאתם מעל גיל 18"],
    ["listening", "מקשיב לך", "מקשיב לך", "מקשיב לכם"],
    [
      "chatSub",
      "נשארו לך {minutes} השבוע",
      "נשארו לך {minutes} השבוע",
      "נשארו לכם {minutes} השבוע",
    ],
    [
      "pauseText",
      "הדקות שנשארו שמורות לך, ואפשר להמשיך מאיפה שעצרנו מתי שנוח לך",
      "הדקות שנשארו שמורות לך, ואפשר להמשיך מאיפה שעצרנו מתי שנוח לך",
      "הדקות שנשארו שמורות לכם, ואפשר להמשיך מאיפה שעצרנו מתי שנוח לכם",
    ],
    [
      "byeText",
      "שמרתי את מה שדיברנו. נשארו לך {minutes} השבוע, ואפשר לחזור מתי שנוח לך",
      "שמרתי את מה שדיברנו. נשארו לך {minutes} השבוע, ואפשר לחזור מתי שנוח לך",
      "שמרתי את מה שדיברנו. נשארו לכם {minutes} השבוע, ואפשר לחזור מתי שנוח לכם",
    ],
    ["weekEndTitle", "איזה כיף שטוב לך כאן 💙", "איזה כיף שטוב לך כאן 💙", "איזה כיף שטוב לכם כאן 💙"],
    ["stopTitle", "אני ממש שמח שסיפרת לי 🤍", "אני ממש שמח שסיפרת לי 🤍", "אני ממש שמח שסיפרתם לי 🤍"],
    ["helpThanksTitle", "תודה שאמרת את האמת 🤍", "תודה שאמרת את האמת 🤍", "תודה שאמרתם את האמת 🤍"],
    [
      "helpThanksBody",
      "עכשיו אדם אמיתי יכול לעזור לך יותר ממני",
      "עכשיו אדם אמיתי יכול לעזור לך יותר ממני",
      "עכשיו אדם אמיתי יכול לעזור לכם יותר ממני",
    ],
    ["carefulTitle", "תודה ששיתפת 🤍", "תודה ששיתפת 🤍", "תודה ששיתפתם 🤍"],
    ["nameRow", "איך לקרוא לך", "איך לקרוא לך", "איך לקרוא לכם"],
    ["nameInput", "השם שלך", "השם שלך", "השם שלכם"],
  ])("%s has its own text in each form", (key, f, m, p) => {
    expect(he[key].f).toBe(f);
    expect(he[key].m).toBe(m);
    expect(he[key].p).toBe(p);
  });

  it("fills the minutes in the chat's tutorial line in every form", () => {
    expect(translate("chatSub", "f", { minutes: "50 דקות" })).toBe("נשארו לך 50 דקות השבוע");
    expect(translate("chatSub", "p", { minutes: "50 דקות" })).toBe("נשארו לכם 50 דקות השבוע");
  });
});

describe("t(key)", () => {
  it.each<[Form, string]>([
    ["f", "ברוכה הבאה"],
    ["m", "ברוך הבא"],
    ["p", "ברוכים הבאים"],
  ])("writes in the address form in scope (%s)", (form, expected) => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <FormProvider form={form}>{children}</FormProvider>
    );
    const { result } = renderHook(() => useT(), { wrapper });

    expect(result.current("signupWelcome")).toBe(expected);
  });
});
