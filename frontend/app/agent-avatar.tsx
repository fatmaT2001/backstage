import { useId } from "react";
import { tone } from "@/lib/theme";

const BACKGROUND = { center: tone("#faf8f3", "#34343a"), edge: tone("#ebe6db", "#0c0c0e") };
const EDGE = tone("rgba(176,138,100,.3)", "transparent");
const SHIRTS = [tone("#6a665e", "#3a3a40"), tone("#68766d", "#33383a"), tone("#b46f59", "#3c373b"), tone("#a0865f", "#3a3733"), tone("#7a947c", "#313439")];

/** A glass portrait for a training agent. The name picks the shirt and hair, so an agent always looks the same. */
export function AgentAvatar({ name, size = 56 }: { name: string; size?: number }) {
  const id = useId().replace(/\W/g, "");
  let seed = 0;
  for (const character of name) seed += character.charCodeAt(0);
  const shirt = SHIRTS[seed % SHIRTS.length];
  const longHair = seed % 2 === 1;
  return <svg className="agent-avatar" width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
    <defs>
      <radialGradient id={`${id}-bg`} cx="50%" cy="38%" r="65%"><stop offset="0" style={{ stopColor: BACKGROUND.center }} /><stop offset="1" style={{ stopColor: BACKGROUND.edge }} /></radialGradient>
      <linearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#fff" stopOpacity=".38" /><stop offset=".45" stopColor="#fff" stopOpacity=".05" /><stop offset="1" stopColor="#fff" stopOpacity=".2" /></linearGradient>
      <clipPath id={`${id}-circle`}><circle cx="32" cy="32" r="31" /></clipPath>
    </defs>
    <circle cx="32" cy="32" r="31" fill={`url(#${id}-bg)`} />
    <g clipPath={`url(#${id}-circle)`}>
      {longHair && <path d="M18 36c0-13 6-21 14-21s14 8 14 21v12H18z" fill="#4a3a30" />}
      <path d="M12 64c1-11 9-17 20-17s19 6 20 17z" style={{ fill: shirt }} />
      <path d="M13 58c3-7 10-11 19-11s16 4 19 11" fill="none" stroke="#fff" strokeOpacity=".14" strokeWidth=".6" />
      <rect x="28" y="38" width="8" height="10" rx="3" fill="#d9a47c" />
      <ellipse cx="32" cy="30" rx="11" ry="12.5" fill="#e8b78f" />
      <path d={longHair ? "M21 29c1-9 5-13 11-13s10 4 11 13c-4-5-17-5-22 0z" : "M21 28c0-9 5-14 11-14s11 5 11 14c-3-4-7-6-11-6s-8 2-11 6z"} fill="#4a3a30" />
      <circle cx="28" cy="31" r="1.3" fill="#3a2c25" />
      <circle cx="36" cy="31" r="1.3" fill="#3a2c25" />
      <path d="M29 36q3 2.5 6 0" fill="none" stroke="#a0644a" strokeWidth="1.4" strokeLinecap="round" />
    </g>
    <circle cx="32" cy="32" r="30.6" fill="none" stroke={`url(#${id}-rim)`} strokeWidth=".7" />
    <circle cx="32" cy="32" r="31" fill="none" style={{ stroke: EDGE }} strokeWidth=".4" />
  </svg>;
}
