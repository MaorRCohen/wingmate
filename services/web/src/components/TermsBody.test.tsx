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

  it("credits the animal models under the text, as the licence asks", async () => {
    stubFetch((call) =>
      call.path === "/terms" ? { status: 200, json: { version: "2026-12-07", text: "תנאים" } } : { status: 404, json: {} },
    );

    render(<TermsBody />);

    await waitFor(() => expect(screen.getByText("תנאים")).toBeTruthy());
    expect(screen.getByText("Animal models by Poly by Google, CC-BY 3.0, via poly.pizza")).toBeTruthy();
  });
});
