// The avatar choice in settings: twelve tiles (the orb and the eleven animals) in one group, the
// chosen one pressed, and a large live preview of it. The tiles show posters, never a live stage, so
// the page holds one WebGL context at most: the preview's.

import type { AvatarId } from "@/api/types";
import { AVATARS } from "@/avatars";
import { useT } from "@/i18n/form";

import { Avatar } from "./Avatar";

export function AvatarPicker({
  chosen,
  onChoose,
}: Readonly<{ chosen: AvatarId; onChoose: (avatar: AvatarId) => void }>) {
  const t = useT();
  return (
    <>
      <fieldset className="avatar-picker">
        <legend className="sr-only">{t("avatarTitle")}</legend>
        {AVATARS.map(({ id, nameKey }) => (
          <button
            key={id}
            type="button"
            className="avatar-tile"
            aria-pressed={id === chosen}
            onClick={() => onChoose(id)}
          >
            <span className="avatar-tile__art">
              <Avatar kind={id} mode="still" />
            </span>
            <span className="avatar-tile__name">{t(nameKey)}</span>
          </button>
        ))}
      </fieldset>
      <div className="avatar-preview">
        <Avatar kind={chosen} size={200} />
      </div>
    </>
  );
}
