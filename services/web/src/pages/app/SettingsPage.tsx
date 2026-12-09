// Settings: one page, in the approved order. The world card and its six swatches re-theme the whole
// app as soon as one is chosen; the other rows save straight away.

import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { AvatarId, PreferencesPatch, WorldId } from "@/api/types";
import { AvatarPicker } from "@/components/avatar/AvatarPicker";
import { Dialog } from "@/components/Dialog";
import { Orb } from "@/components/Orb";
import { PasswordField } from "@/components/PasswordField";
import { PremiumDialog } from "@/components/PremiumDialog";
import { TextField } from "@/components/TextField";
import { useT } from "@/i18n/form";
import { FORMS, type Form, type Key } from "@/i18n/he";
import { useSession } from "@/session/context";
import { WORLDS } from "@/worlds";

const FORM_KEYS: Record<Form, Key> = { f: "formFeminine", m: "formMasculine", p: "formPlural" };

export function SettingsPage() {
  const t = useT();
  const navigate = useNavigate();
  const { me, setMe } = useSession();
  const [problem, setProblem] = useState<Key | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [premiumOpen, setPremiumOpen] = useState(false);

  if (me === null) return null; // RequireAccount only lets a signed-in account here

  async function update(fields: PreferencesPatch): Promise<boolean> {
    setProblem(null);
    try {
      setMe(await api.patchPreferences(fields));
      return true;
    } catch (error) {
      setProblem(errorKey(error, "saveSettings"));
      return false;
    }
  }

  /** Saves one choice at once: the app shows it before the save returns, and puts it back if the save fails. */
  async function choose(change: PreferencesPatch) {
    if (me === null) return;
    const before = me;
    setMe({ ...me, ...change });
    setProblem(null);
    try {
      setMe(await api.patchPreferences(change));
    } catch (error) {
      setMe(before);
      setProblem(errorKey(error, "saveSettings"));
    }
  }

  async function chooseWorld(world: WorldId) {
    if (me === null || world === me.theme) return;
    await choose({ theme: world });
  }

  async function chooseAvatar(avatar: AvatarId) {
    if (me === null || avatar === me.avatar) return;
    await choose({ avatar });
  }

  async function toggleReminders() {
    if (me === null) return;
    setProblem(null);
    try {
      const { reminders } = await api.setReminders(!me.reminder_consent);
      setMe({ ...me, reminder_consent: reminders });
    } catch (error) {
      setProblem(errorKey(error, "saveSettings"));
    }
  }

  async function logout() {
    setProblem(null);
    try {
      await api.logout();
      setMe(null);
      navigate("/login", { replace: true });
    } catch (error) {
      setProblem(errorKey(error, "other"));
    }
  }

  const currentWorld = WORLDS.find((world) => world.id === me.theme);

  return (
    <>
      <h1 className="title" style={{ fontSize: 28 }}>
        {t("settingsTitle")}
      </h1>

      <section className="glass settings-card" aria-labelledby="settings-world">
        <p id="settings-world" className="settings-card__label">
          {t("worldCardLabel")}
        </p>
        <div className="world-card" data-theme={me.theme}>
          <span className="world-card__glow" aria-hidden="true" />
          <Orb className="world-card__orb" />
          <p className="world-card__name">{t(currentWorld?.nameKey ?? "worldAurora")}</p>
          <div className="world-dots">
            {WORLDS.map((world) => (
              <button
                key={world.id}
                type="button"
                aria-label={t(world.nameKey)}
                aria-pressed={world.id === me.theme}
                onClick={() => chooseWorld(world.id)}
              />
            ))}
          </div>
        </div>
        <div className="swatches">
          {WORLDS.map((world) => (
            <button
              key={world.id}
              type="button"
              className="swatch"
              data-theme={world.id}
              aria-pressed={world.id === me.theme}
              onClick={() => chooseWorld(world.id)}
            >
              {t(world.nameKey)}
            </button>
          ))}
        </div>
      </section>

      <section className="glass settings-card" aria-labelledby="settings-avatar">
        <p id="settings-avatar" className="settings-card__label">
          {t("avatarTitle")}
        </p>
        <AvatarPicker chosen={me.avatar} onChoose={chooseAvatar} />
      </section>

      {problem !== null ? (
        <p role="alert" className="notice">
          {t(problem)}
        </p>
      ) : null}

      <section className="glass settings-card">
        <NameRow name={me.display_name} onSave={(name) => update({ display_name: name })} />
        <div className="row">
          <span>{t("addressRow")}</span>
          <fieldset className="segment">
            <legend className="sr-only">{t("addressRow")}</legend>
            {FORMS.map((form) => (
              <button
                key={form}
                type="button"
                aria-pressed={form === me.address_form}
                onClick={() => update({ address_form: form })}
              >
                {t(FORM_KEYS[form])}
              </button>
            ))}
          </fieldset>
        </div>
        <SwitchRow label={t("remindersRow")} checked={me.reminder_consent} onToggle={toggleReminders} />
        <button type="button" className="row row-button" onClick={() => setPremiumOpen(true)}>
          <span>{t("premiumRow")}</span>
          <span className="row__value">
            {t("premiumDetails")} <span aria-hidden="true">‹</span>
          </span>
        </button>
      </section>

      <section className="glass settings-card">
        <Link to="/app/terms" className="row row-button">
          <span>{t("termsRow")}</span>
          <span aria-hidden="true">‹</span>
        </Link>
        <button type="button" className="row row-button" onClick={logout}>
          <span>{t("logout")}</span>
          <span aria-hidden="true">‹</span>
        </button>
        <button
          type="button"
          className="row row-button row--danger"
          onClick={() => setDeleteOpen(true)}
        >
          <span>{t("deleteRow")}</span>
          <span aria-hidden="true">‹</span>
        </button>
      </section>

      {premiumOpen ? <PremiumDialog onClose={() => setPremiumOpen(false)} /> : null}
      {deleteOpen ? <DeleteAccount onClose={() => setDeleteOpen(false)} /> : null}
    </>
  );
}

function NameRow({
  name,
  onSave,
}: Readonly<{ name: string | null; onSave: (name: string | null) => Promise<boolean> }>) {
  const t = useT();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");

  if (!editing) {
    return (
      <div className="row">
        <span>{t("nameRow")}</span>
        <button
          type="button"
          className="row__button"
          onClick={() => {
            setDraft(name ?? "");
            setEditing(true);
          }}
        >
          <span className="row__value">{name ?? t("nameEmpty")}</span>
        </button>
      </div>
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = draft.trim();
    // An empty name clears it: the server takes null for that.
    if (await onSave(trimmed === "" ? null : trimmed)) {
      setEditing(false);
    }
  }

  return (
    <form className="settings-edit" onSubmit={submit}>
      <TextField
        label={t("nameInput")}
        name="display_name"
        autoComplete="nickname"
        maxLength={40}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
      />
      <div className="dialog__actions">
        <button type="button" className="ghost-button" onClick={() => setEditing(false)}>
          {t("cancel")}
        </button>
        <button type="submit" className="cta cta--small">
          {t("save")}
        </button>
      </div>
    </form>
  );
}

function SwitchRow({
  label,
  checked,
  onToggle,
}: Readonly<{ label: string; checked: boolean; onToggle: () => void }>) {
  const id = useId();
  return (
    <div className="row">
      <span id={id}>{label}</span>
      <button
        type="button"
        role="switch"
        className="switch"
        aria-checked={checked}
        aria-labelledby={id}
        onClick={onToggle}
      />
    </div>
  );
}

/** Deleting asks for the password again: a stolen session alone cannot delete the account. */
function DeleteAccount({ onClose }: Readonly<{ onClose: () => void }>) {
  const t = useT();
  const navigate = useNavigate();
  const { setMe } = useSession();
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<Key | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      await api.deleteAccount(password);
      setMe(null);
      navigate("/login", { replace: true });
    } catch (error) {
      setProblem(errorKey(error, "deleteAccount"));
      setBusy(false);
    }
  }

  return (
    <Dialog titleId="delete-title" onClose={onClose}>
      <h2 id="delete-title" className="dialog__title">
        {t("deleteTitle")}
      </h2>
      <p className="dialog__text">{t("deleteText")}</p>
      <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 16 }} noValidate>
        <PasswordField
          label={t("passwordPlain")}
          name="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        {problem !== null ? (
          <p role="alert" className="notice">
            {t(problem)}
          </p>
        ) : null}
        <div className="dialog__actions">
          <button type="button" className="ghost-button" onClick={onClose} disabled={busy}>
            {t("cancel")}
          </button>
          <button type="submit" className="danger-button" disabled={busy || password === ""}>
            {t("remove")}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
