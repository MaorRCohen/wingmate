import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { stubFetch } from "@/test/fixtures";

import { TermsBody } from "./TermsBody";

describe("the terms text", () => {
  it("is read right to left, one paragraph per block", async () => {
    stubFetch((call) =>
      call.path === "/terms"
        ? { status: 200, json: { version: "2026-12-07", text: "שורה ראשונה\nשורה שנייה\n\nבלוק שני" } }
        : { status: 404, json: {} },
    );

    const { container } = render(<TermsBody />);

    await waitFor(() => expect(screen.getByText(/שורה ראשונה/)).toBeTruthy());
    const root = container.querySelector(".terms");
    expect(root?.getAttribute("dir")).toBe("rtl");
    const paragraphs = [...container.querySelectorAll(".terms__paragraph")].map((p) => p.textContent);
    expect(paragraphs).toEqual(["שורה ראשונה\nשורה שנייה", "בלוק שני"]);
  });

  it("shows the animal-model credit as one more paragraph of the text, not a separate line", async () => {
    const credit = "מודלי החיות התלת־ממדיים: Poly by Google, ברישיון CC-BY 3.0, דרך poly.pizza";
    stubFetch((call) =>
      call.path === "/terms"
        ? { status: 200, json: { version: "2026-12-11", text: `תנאים\n\n${credit}` } }
        : { status: 404, json: {} },
    );

    const { container } = render(<TermsBody />);

    await waitFor(() => expect(screen.getByText(credit)).toBeTruthy());
    const paragraphs = [...container.querySelectorAll(".terms__paragraph")].map((p) => p.textContent);
    expect(paragraphs).toEqual(["תנאים", credit]);
    expect(container.querySelector(".terms__credit")).toBeNull();
  });
});
