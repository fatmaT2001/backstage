import { Character, type Look } from "./character";

const COACH: Look = { skin: 2, hair: "swept", hairColor: "chestnut", top: "taupe", headset: true };

/** Backstage's coach, a stage manager with a headset. It is also the logo. */
export function BackstageAvatar({ size }: { size: number }) {
  return <Character look={COACH} size={size} />;
}
