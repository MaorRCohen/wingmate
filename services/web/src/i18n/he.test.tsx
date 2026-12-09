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
    expect(translate("minutesPill", "p", { minutes: 34 })).toBe("⏳ 34 דק' השבוע");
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
