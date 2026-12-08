import { describe, expect, it } from "vitest";

import { isAtLeast18 } from "./age";
import { looksLikeEmail } from "./email";

describe("looksLikeEmail", () => {
  it.each(["noa@example.com", "  noa@example.com  ", "a.b@sub.example.co.il"])("accepts %s", (value) => {
    expect(looksLikeEmail(value)).toBe(true);
  });

  it.each(["", "noa", "noa@", "@example.com", "noa@example", "noa@example.", "no a@example.com", "a@b@c.com"])(
    "refuses %j",
    (value) => {
      expect(looksLikeEmail(value)).toBe(false);
    },
  );
});

describe("isAtLeast18", () => {
  const today = new Date(Date.UTC(2026, 11, 8)); // 8 December 2026

  it("is 18 on the birthday itself", () => {
    expect(isAtLeast18("2008-12-08", today)).toBe(true);
  });

  it("is not 18 the day before the birthday", () => {
    expect(isAtLeast18("2008-12-09", today)).toBe(false);
  });

  it("counts a birthday earlier in the year as passed", () => {
    expect(isAtLeast18("2008-01-01", today)).toBe(true);
  });

  it("refuses a date that is not YYYY-MM-DD", () => {
    expect(isAtLeast18("", today)).toBe(false);
    expect(isAtLeast18("08/12/1980", today)).toBe(false);
  });
});
