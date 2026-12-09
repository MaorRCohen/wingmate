// The foot of the chat: the time notice, a line for a failed send, and the box with its send button.

import type { FormEvent } from "react";

import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";

import { TimeBanner } from "./TimeBanner";

export type Banner = { premium: boolean } | null;

export function Composer({
  draft,
  thinking,
  notice,
  banner,
  minutes,
  onDraftChange,
  onSubmit,
  onPremium,
  onDismissBanner,
}: Readonly<{
  draft: string;
  thinking: boolean;
  notice: Key | null;
  banner: Banner;
  minutes: number;
  onDraftChange: (text: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onPremium: () => void;
  onDismissBanner: () => void;
}>) {
  const t = useT();
  return (
    <div className="talk-composer">
      {banner !== null ? (
        <TimeBanner
          minutes={minutes}
          premium={banner.premium}
          onPremium={onPremium}
          onClose={onDismissBanner}
        />
      ) : null}
      {notice !== null ? (
        <p role="alert" className="talk-notice">
          {t(notice)}
        </p>
      ) : null}
      <form className="chat-box" onSubmit={onSubmit}>
        <input
          className="chat-box__input"
          value={draft}
          placeholder={t("chatPlaceholder")}
          aria-label={t("messageLabel")}
          onChange={(event) => onDraftChange(event.target.value)}
        />
        <button type="submit" className="cta cta--small" disabled={thinking || draft.trim() === ""}>
          {t("send")}
        </button>
      </form>
    </div>
  );
}
