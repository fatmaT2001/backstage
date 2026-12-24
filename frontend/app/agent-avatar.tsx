import type { Avatar } from "@/lib/api";
import { Character, type Look } from "./character";

const LOOKS: Record<Avatar, Look> = {
  mona: { skin: 1, hair: "bun", hairColor: "chestnut", glasses: "rectangular", top: "blouse" },
  layla: { skin: 3, headscarf: true, top: "cardigan" },
  nour: { skin: 2, hair: "parted", hairColor: "dark", top: "turtleneck" },
  huda: { skin: 1, hair: "bun", hairColor: "grey", glasses: "browline", top: "blazer" },
  tarek: { skin: 3, hair: "short", hairColor: "brown", facialHair: "beard", top: "blazer" },
  yousef: { skin: 4, hair: "curly", hairColor: "dark", top: "hoodie" },
  omar: { skin: 3, hair: "swept", hairColor: "grey", glasses: "round", top: "turtleneck" },
  adam: { skin: 5, hair: "short", hairColor: "dark", facialHair: "stubble", top: "taupe" },
};
const AVATARS = Object.keys(LOOKS) as Avatar[];

/** A partner's portrait from the avatar kit: the look the General Assistant picked. Partners made before looks existed get one from their name, so they always look the same. */
export function AgentAvatar({ name, avatar, size = 56 }: { name: string; avatar: Avatar | null; size?: number }) {
  let seed = 0;
  for (const character of name) seed += character.charCodeAt(0);
  return <Character look={LOOKS[avatar ?? AVATARS[seed % AVATARS.length]]} size={size} className="character agent-avatar" />;
}
