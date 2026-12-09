import type { AvatarId } from "@/api/types";
import { DEFAULT_AVATAR } from "@/avatars";
import { useSession } from "@/session/context";

/** The avatar the signed-in account chose (the orb until a choice is saved). */
export function useMyAvatar(): AvatarId {
  return useSession().me?.avatar ?? DEFAULT_AVATAR;
}
