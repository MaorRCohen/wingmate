// "מה Wingmate יודע עליי": a plain list. Each line can be edited in place, or deleted with an undo
// for five seconds. No tags, no categories: the list is what the assistant knows, in its own words.

import { useState } from "react";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { Memory } from "@/api/types";
import { useT } from "@/i18n/form";

import { memoryLine } from "./memorySource";
import { useMemories } from "./useMemories";

/** The source chip and the day under a memory's text. */
function MemoryMeta({ memory }: Readonly<{ memory: Memory }>) {
  const t = useT();
  const { chip, date, dateTime } = memoryLine(memory);
  return (
    <p className="memory__meta">
      {chip === null ? null : <span className="memory__chip">{t(chip)}</span>}
      <time dateTime={dateTime}>{date}</time>
    </p>
  );
}

export function MemoriesView() {
  const t = useT();
  const memories = useMemories();
  const [editing, setEditing] = useState<string | null>(null);
  const [editText, setEditText] = useState("");

  if (memories.loading) return <p className="subtitle">{t("loadingText")}</p>;

  function startEdit(memory: Memory) {
    setEditing(memory.key);
    setEditText(memory.text);
  }

  async function saveEdit(memory: Memory) {
    const text = editText.trim();
    if (text === "") return;
    try {
      memories.replace(await api.editMemory(memory.key, text));
      setEditing(null);
    } catch (error: unknown) {
      memories.setFailed(errorKey(error, "other"));
    }
  }

  return (
    <>
      <p className="privacy-note">{t("privacyNote")}</p>
      {memories.failed === null ? null : (
        <p role="alert" className="notice">
          {t(memories.failed)}
        </p>
      )}
      {memories.items.length === 0 ? (
        <p className="muted">{t("memoriesEmpty")}</p>
      ) : (
        <ul className="memory-list">
          {memories.items.map((memory) => (
            <li key={memory.key} className="memory glass">
              {editing === memory.key ? (
                <>
                  <textarea
                    className="memory__edit"
                    aria-label={t("memoryEditLabel")}
                    value={editText}
                    onChange={(event) => setEditText(event.target.value)}
                  />
                  <div className="memory__edit-actions">
                    <button
                      type="button"
                      className="cta"
                      disabled={editText.trim() === ""}
                      onClick={() => void saveEdit(memory)}
                    >
                      {t("save")}
                    </button>
                    <button type="button" className="ghost-button" onClick={() => setEditing(null)}>
                      {t("cancel")}
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <div className="memory__body">
                    <p className="memory__text">{memory.text}</p>
                    <MemoryMeta memory={memory} />
                  </div>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={t("editMemory")}
                    onClick={() => startEdit(memory)}
                  >
                    ✏️
                  </button>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={t("deleteMemory")}
                    onClick={() => memories.remove(memory)}
                  >
                    🗑
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {memories.deleting === null ? null : (
        <output className="toast">
          <span>{t("memoryDeleted")}</span>
          <button type="button" className="toast__undo" onClick={memories.undo}>
            {t("cancel")}
          </button>
        </output>
      )}
    </>
  );
}

