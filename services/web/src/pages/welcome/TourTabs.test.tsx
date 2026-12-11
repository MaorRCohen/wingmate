// The tutorial's tab card: the chat line states the week's full budget (50 minutes), in the account's form.

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FormProvider } from "@/i18n/FormProvider";
import type { Form } from "@/i18n/he";

import { TourTabs } from "./TourTabs";

function chatCard(form: Form) {
  return render(
    <FormProvider form={form}>
      <TourTabs tab={0} onNext={() => undefined} />
    </FormProvider>,
  );
}

describe("the tutorial's chat tab", () => {
  it("says the week starts with 50 minutes, in the feminine form", () => {
    chatCard("f");

    expect(screen.getByText("נשארו לך 50 דקות השבוע")).toBeTruthy();
    expect(screen.queryByText(/45/)).toBeNull();
  });

  it("says the same in the plural form", () => {
    chatCard("p");

    expect(screen.getByText("נשארו לכם 50 דקות השבוע")).toBeTruthy();
  });
});
