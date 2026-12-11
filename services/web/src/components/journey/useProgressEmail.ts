// The progress email's state on the journey page: the status (GET /me/progress-email) and the request
// (POST /me/progress-email). 202 means it is on its way. 409 means the status changed under the user,
// so the status is read again and the card shows what the server now says. Any other failure is a
// soft error, and the same button tries again.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import type { ProgressEmail } from "@/api/types";

export type ProgressStatus = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; email: ProgressEmail };

/** Where the request stands: nothing sent yet, sending, sent (for this visit), or failed (try again). */
export type SendState = "idle" | "sending" | "sent" | "failed";

async function readStatus(): Promise<ProgressStatus> {
  try {
    return { kind: "ready", email: await api.progressEmail() };
  } catch {
    return { kind: "failed" };
  }
}

async function sendRequest(): Promise<"sent" | "not_yet" | "failed"> {
  try {
    await api.requestProgressEmail();
    return "sent";
  } catch (error) {
    return error instanceof ApiError && error.status === 409 ? "not_yet" : "failed";
  }
}

export function useProgressEmail() {
  const [status, setStatus] = useState<ProgressStatus>({ kind: "loading" });
  const [send, setSend] = useState<SendState>("idle");

  const refresh = useCallback(() => {
    void readStatus().then(setStatus);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const reload = useCallback(() => {
    setStatus({ kind: "loading" });
    refresh();
  }, [refresh]);

  const ask = useCallback(async () => {
    setSend("sending");
    const outcome = await sendRequest();
    if (outcome === "sent") {
      setSend("sent");
      return;
    }
    setSend(outcome === "failed" ? "failed" : "idle");
    if (outcome === "not_yet") refresh();
  }, [refresh]);

  return { status, send, ask, reload };
}
