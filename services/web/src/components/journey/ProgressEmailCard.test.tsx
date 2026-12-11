// The progress email card at the top of "המסע שלי": its three states, the send, the 409, the errors
// and the address forms. Synthetic data only: the persona is Noa. The network is stubbed.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ProgressEmail } from "@/api/types";
import { FormProvider } from "@/i18n/FormProvider";
import type { Form } from "@/i18n/he";
import { stubFetch, type Answer, type Call } from "@/test/fixtures";

import { ProgressEmailCard } from "./ProgressEmailCard";

const NOT_YET: ProgressEmail = { eligible: false, weeks_with_talks: 1, weeks_needed: 3 };
const ELIGIBLE: ProgressEmail = { eligible: true, weeks_with_talks: 4, weeks_needed: 0 };
const NOT_YET_AFTER_SENDING: ProgressEmail = { eligible: false, weeks_with_talks: 4, weeks_needed: 4 };

type Server = {
  status: ProgressEmail | "fail";
  post: { status: number };
};

/** The card's two calls. `server` is read on every call, so a test can change the answers between them. */
function serve(server: Server): Call[] {
  return stubFetch((call) => {
    if (call.method === "GET" && call.path === "/me/progress-email") {
      return server.status === "fail" ? { status: 500 } : { status: 200, json: server.status };
    }
    if (call.method === "POST" && call.path === "/me/progress-email") {
      return server.post;
    }
    return { status: 404 };
  });
}

function renderCard(form: Form = "f") {
  return render(
    <FormProvider form={form}>
      <ProgressEmailCard />
    </FormProvider>,
  );
}

function filledPips(): number {
  return document.querySelectorAll('.pips > i[data-on="true"]').length;
}

function allPips(): number {
  return document.querySelectorAll(".pips > i").length;
}

function callsOf(calls: Call[], method: string): Call[] {
  return calls.filter((call) => call.method === method);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("before four weeks of talks", () => {
  it("says what the email will bring, and offers no button", async () => {
    serve({ status: NOT_YET, post: { status: 202 } });
    renderCard("f");

    expect(await screen.findByText("אחרי 4 שבועות של שיחות אשלח לך דוח על החוזקות שלך, השיחות והמשימות שקבענו יחד")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows four pips with the weeks already talked filled", async () => {
    serve({ status: NOT_YET, post: { status: 202 } });
    renderCard("f");

    await screen.findByText(/אחרי 4 שבועות/);
    expect(filledPips()).toBe(1);
  });

  it("shows four pips in all", async () => {
    serve({ status: NOT_YET, post: { status: 202 } });
    renderCard("f");

    await screen.findByText(/אחרי 4 שבועות/);
    expect(allPips()).toBe(4);
  });

  it("leaves every pip empty when no talk week is counted yet", async () => {
    serve({ status: { eligible: false, weeks_with_talks: 0, weeks_needed: 4 }, post: { status: 202 } });
    renderCard("f");

    await screen.findByText(/אחרי 4 שבועות/);
    expect(filledPips()).toBe(0);
  });
});

describe("eligible", () => {
  it("says what the email holds, with the button and the consent line under it", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("f");

    expect(await screen.findByText("במייל יהיו החוזקות שלך, השיחות, והמשימות שקבענו יחד")).toBeTruthy();
    expect(screen.getByRole("button", { name: "שלחי לי מייל התקדמות" })).toBeTruthy();
    expect(screen.getByText("המייל נשלח לכתובת שלך ועשוי לכלול מידע מהשיחות")).toBeTruthy();
  });

  it("sends the request when the button is pressed", async () => {
    const calls = serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));

    await screen.findByText("המייל בדרך אלייך");
    expect(callsOf(calls, "POST")).toHaveLength(1);
  });

  it("shows the sent state after 202, with the next email's timing", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));

    expect(await screen.findByText("הבא יגיע אחרי עוד 4 שבועות של שיחות")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("disables the button while the request is in flight", async () => {
    let answer: (value: Answer) => void = () => undefined;
    stubFetch((call) => {
      if (call.method === "POST") {
        return new Promise<Answer>((resolve) => {
          answer = resolve;
        });
      }
      return { status: 200, json: ELIGIBLE };
    });
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));

    expect((await screen.findByRole("button", { name: "שולחים את המייל" })).hasAttribute("disabled")).toBe(true);
    answer({ status: 202 });
  });
});

describe("a 409 (not yet eligible)", () => {
  it("fetches the status again and shows the before-four-weeks state", async () => {
    // The server stops counting the request as eligible once it has refused it.
    let refused = false;
    const calls = stubFetch((call) => {
      if (call.method === "POST") {
        refused = true;
        return { status: 409 };
      }
      return { status: 200, json: refused ? NOT_YET : ELIGIBLE };
    });
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));

    await waitFor(() => expect(callsOf(calls, "GET")).toHaveLength(2));
    expect(await screen.findByText(/אחרי 4 שבועות/)).toBeTruthy();
  });
});

describe("errors", () => {
  it("shows a soft error, and the button stays to try again", async () => {
    serve({ status: ELIGIBLE, post: { status: 503 } });
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByRole("button", { name: "שלחי לי מייל התקדמות" })).toBeTruthy();
  });

  it("sends again when the button is pressed after an error, and shows the sent state", async () => {
    const server: Server = { status: ELIGIBLE, post: { status: 500 } };
    serve(server);
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));
    await screen.findByRole("alert");

    server.post = { status: 202 };
    fireEvent.click(screen.getByRole("button", { name: "שלחי לי מייל התקדמות" }));

    expect(await screen.findByText("המייל בדרך אלייך")).toBeTruthy();
  });

  it("treats a network failure like a server error", async () => {
    stubFetch((call) => {
      if (call.method === "POST") throw new TypeError("Failed to fetch");
      return { status: 200, json: ELIGIBLE };
    });
    renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));

    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("shows a load error with a retry when the status cannot be read", async () => {
    const server: Server = { status: "fail", post: { status: 202 } };
    serve(server);
    renderCard("f");

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByRole("button", { name: "לנסות שוב" })).toBeTruthy();
  });

  it("reads the status again from the retry after a load error", async () => {
    const server: Server = { status: "fail", post: { status: 202 } };
    const calls = serve(server);
    renderCard("f");
    await screen.findByRole("alert");

    server.status = NOT_YET;
    fireEvent.click(screen.getByRole("button", { name: "לנסות שוב" }));

    expect(await screen.findByText(/אחרי 4 שבועות/)).toBeTruthy();
    expect(callsOf(calls, "GET")).toHaveLength(2);
  });
});

describe("the address forms", () => {
  it("writes the button in the plural form", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("p");

    expect(await screen.findByRole("button", { name: "שלחו לי מייל התקדמות" })).toBeTruthy();
  });

  it("writes the button in the masculine form", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("m");

    expect(await screen.findByRole("button", { name: "שלח לי מייל התקדמות" })).toBeTruthy();
  });

  it("writes the consent line to the plural address", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("p");

    expect(await screen.findByText("המייל נשלח לכתובת שלכם ועשוי לכלול מידע מהשיחות")).toBeTruthy();
  });

  it("writes the sent state to the masculine address", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    renderCard("m");
    fireEvent.click(await screen.findByRole("button", { name: "שלח לי מייל התקדמות" }));

    expect(await screen.findByText("המייל בדרך אליך")).toBeTruthy();
  });

  it("writes the before-four-weeks text to the plural address", async () => {
    serve({ status: NOT_YET, post: { status: 202 } });
    renderCard("p");

    expect(await screen.findByText("אחרי 4 שבועות של שיחות אשלח לכם דוח על החוזקות שלכם, השיחות והמשימות שקבענו יחד")).toBeTruthy();
  });
});

describe("the sent state", () => {
  it("is shown for the visit only: a new visit reads the status again", async () => {
    serve({ status: ELIGIBLE, post: { status: 202 } });
    const first = renderCard("f");
    fireEvent.click(await screen.findByRole("button", { name: "שלחי לי מייל התקדמות" }));
    await screen.findByText("המייל בדרך אלייך");
    first.unmount();

    serve({ status: NOT_YET_AFTER_SENDING, post: { status: 202 } });
    renderCard("f");

    expect(await screen.findByText(/אחרי 4 שבועות/)).toBeTruthy();
  });
});
