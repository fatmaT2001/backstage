"use client";

import { useEffect, useId, useRef, useState } from "react";
import { tone } from "@/lib/theme";

export type Look = {
  skin: 1 | 2 | 3 | 4 | 5;
  hair?: "swept" | "short" | "bun" | "curly" | "parted";
  hairColor?: "chestnut" | "brown" | "dark" | "grey";
  facialHair?: "beard" | "stubble" | "mustache";
  glasses?: "rectangular" | "round" | "browline";
  headscarf?: boolean;
  top: "taupe" | "blazer" | "blouse" | "hoodie" | "cardigan" | "turtleneck";
  headset?: boolean;
};

type Skin = { light: string; base: string; shade: string; line: string; ear: string };
type HairColor = { base: string; shine: string; dark: string };
type Gaze = { x: number; y: number };

const SKIN: Record<Look["skin"], Skin> = {
  1: { light: "#fae3d3", base: "#f1cab1", shade: "#e2ae92", line: "#c98f72", ear: "#e8b89c" },
  2: { light: "#f7d7bd", base: "#ecbc98", shade: "#d9a07a", line: "#b67d5d", ear: "#dfa985" },
  3: { light: "#ecc19d", base: "#d9a079", shade: "#c48660", line: "#a56a4a", ear: "#cc9068" },
  4: { light: "#daa47b", base: "#c4875c", shade: "#ab6f46", line: "#8c5638", ear: "#b8794f" },
  5: { light: "#c2835a", base: "#a7683f", shade: "#8c5331", line: "#6e3d22", ear: "#9a5c36" },
};

const HAIR_COLOR: Record<NonNullable<Look["hairColor"]>, HairColor> = {
  chestnut: { base: "#7b5642", shine: "#9c7761", dark: "#5f412f" },
  brown: { base: "#5e4131", shine: "#7d5d4a", dark: "#46301f" },
  dark: { base: "#4b3427", shine: "#6a4e3e", dark: "#33231a" },
  grey: { base: "#9c9b97", shine: "#c6c5c0", dark: "#7d7c78" },
};

const BACKGROUND = { center: tone("#faf8f3", "#34343a"), edge: tone("#ebe6db", "#0c0c0e") };
const SHEEN = tone("rgba(255,255,255,.55)", "rgba(255,255,255,.05)");
const EDGE = tone("rgba(176,138,100,.3)", "transparent");

const TOP_COLOR: Record<Look["top"], { light: string; base: string; dark: string }> = {
  taupe: { light: tone("#7c776e", "#4a4a50"), base: tone("#6a665e", "#2f2f34"), dark: tone("#56534d", "#1c1c20") },
  blazer: { light: tone("#958c7c", "#55555c"), base: tone("#847b6b", "#38383e"), dark: tone("#6e6657", "#222226") },
  blouse: { light: tone("#c4826b", "#5a5458"), base: tone("#b46f59", "#3c373b"), dark: tone("#9c5b47", "#262225") },
  hoodie: { light: tone("#8aa38b", "#4f5452"), base: tone("#7a947c", "#343937"), dark: tone("#68816a", "#202423") },
  cardigan: { light: tone("#b0966f", "#57534d"), base: tone("#a0865f", "#3a3733"), dark: tone("#8b724e", "#24221f") },
  turtleneck: { light: tone("#74837a", "#4b4e53"), base: tone("#68766d", "#313439"), dark: tone("#5a675f", "#1e2023") },
};

const SCARF = { light: "#cfaa9b", base: "#c09888", dark: "#a67f70" };

const HEAD = "M100 50C122 50 136 64 136 86C136 104 128 120 116 128C110 132 105 134 100 134C95 134 90 132 84 128C72 120 64 104 64 86C64 64 78 50 100 50Z";
const BODY = "M24 200L24 176C24 158 46 147 80 142L120 142C154 147 176 158 176 176L176 200Z";
const SCARF_BACK = "M54.5 96C50.5 56 72 29 100 29C128 29 149.5 56 145.5 96C146.5 120 150 140 156 156C134 167 66 167 44 156C50 140 53.5 120 54.5 96Z";
const SCARF_FRONT = "M57 116C55 136 50 149 44 156C66 167 134 167 156 156C150 149 145 136 143 116C135 128 120 131 100 131C80 131 65 128 57 116Z";
const SCARF_FRAME = "M63 94C60.5 60 78 42 100 42C122 42 139.5 60 137 94C135 72 122 57.5 100 57.5C78 57.5 65 72 63 94Z";
const BEARD = "M63.5 90L67.5 90C70 100 76 106 84 107.5C90 104.5 110 104.5 116 107.5C124 106 130 100 132.5 90L136.5 90C137 111 129 127 116.5 133C110 136.5 105 138 100 138C95 138 90 136.5 83.5 133C71 127 63 111 63.5 90Z";
const MUSTACHE = "M87.5 110C91.5 106.6 96.8 106.8 100 108.6C103.2 106.8 108.5 106.6 112.5 110C108.5 111.4 103.5 110.8 100 110.3C96.5 110.8 91.5 111.4 87.5 110Z";

const PARTED = "M62 94C59 61 77 41 100 41C123 41 141 61 138 94C135.5 80 129 68 119 62C110 57.5 103.5 58 100 64.5C96.5 58 90 57.5 81 62C71 68 64.5 80 62 94Z";
const SHORT = "M63.5 87C61.5 59 78 42 100 42C122 42 138.5 59 136.5 87C134.5 75 131 67 125 62.5C113 57.5 87 57.5 75 62.5C69 67 65.5 75 63.5 87Z";
const HAIR_FRONT = {
  swept: "M62.5 91C59.5 62 76 40 100 40C124 40 140.5 62 137.5 91C135 82 133.5 72 128 66C118 58 82 58 72 66C66.5 72 65 82 62.5 91Z",
  short: SHORT,
  bun: PARTED,
  curly: SHORT,
  parted: PARTED,
};
const HAIR_SHINE = {
  swept: "M75 53Q100 41 125 53",
  short: "M77 53Q100 44 123 53",
  bun: "M80 50Q90 45 98 47M102 47Q110 45 120 50",
  parted: "M80 50Q90 45 98 47M102 47Q110 45 120 50",
};
const CURLS = [[64, 80, 8.5], [68, 64, 10.5], [80, 50, 11], [97, 43, 11.5], [114, 45, 11], [127, 55, 10.5], [134, 70, 9.5], [137, 84, 7.5], [88, 59, 9], [106, 56, 9], [121, 66, 8.5]];

// How far the irises move from the middle of the eye, in the portrait's 200-unit box.
const GAZE_X = 2.6;
const GAZE_Y = 1.6;

/** A portrait from the avatar kit: one shared face, with the parts `look` names. The eyes follow the cursor. */
export function Character({ look, size, className = "character" }: { look: Look; size: number; className?: string }) {
  const id = useId().replace(/\W/g, "");
  const ref = useRef<SVGSVGElement>(null);
  const [gaze, setGaze] = useState<Gaze>({ x: 0, y: 0 });
  const skin = SKIN[look.skin];
  const hair = HAIR_COLOR[look.hairColor ?? "chestnut"];
  const top = TOP_COLOR[look.top];

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    function follow(event: MouseEvent) {
      const box = ref.current!.getBoundingClientRect();
      // The eyes sit 44% of the way down the portrait.
      const dx = event.clientX - (box.left + box.width / 2);
      const dy = event.clientY - (box.top + box.height * 0.44);
      const distance = Math.hypot(dx, dy) || 1;
      const reach = Math.min(1, distance / 240);
      setGaze({ x: (dx / distance) * GAZE_X * reach, y: (dy / distance) * GAZE_Y * reach });
    }
    window.addEventListener("mousemove", follow);
    return () => window.removeEventListener("mousemove", follow);
  }, []);

  return <svg ref={ref} className={className} width={size} height={size} viewBox="0 0 200 200" aria-hidden="true">
    <defs>
      <radialGradient id={`${id}-bg`} cx="50%" cy="38%" r="65%"><stop offset="0" style={{ stopColor: BACKGROUND.center }} /><stop offset="1" style={{ stopColor: BACKGROUND.edge }} /></radialGradient>
      <linearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#fff" stopOpacity=".38" /><stop offset=".45" stopColor="#fff" stopOpacity=".05" /><stop offset="1" stopColor="#fff" stopOpacity=".2" /></linearGradient>
      <linearGradient id={`${id}-sheen`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" style={{ stopColor: SHEEN }} /><stop offset="1" stopColor="#fff" stopOpacity="0" /></linearGradient>
      <linearGradient id={`${id}-skin`} x1=".25" y1="0" x2=".75" y2="1"><stop offset="0" stopColor={skin.light} /><stop offset=".55" stopColor={skin.base} /><stop offset="1" stopColor={skin.shade} /></linearGradient>
      <linearGradient id={`${id}-top`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" style={{ stopColor: top.light }} /><stop offset=".5" style={{ stopColor: top.base }} /><stop offset="1" style={{ stopColor: top.dark }} /></linearGradient>
      <linearGradient id={`${id}-scarf`} gradientUnits="userSpaceOnUse" x1="0" y1="29" x2="0" y2="167"><stop offset="0" stopColor={SCARF.light} /><stop offset="1" stopColor={SCARF.base} /></linearGradient>
      <clipPath id={`${id}-circle`}><circle cx="100" cy="100" r="97" /></clipPath>
    </defs>
    <circle cx="100" cy="100" r="97" fill={`url(#${id}-bg)`} />
    <g clipPath={`url(#${id}-circle)`}>
      {look.headscarf ? <path d={SCARF_BACK} fill={`url(#${id}-scarf)`} /> : <HairBack hair={look.hair} color={hair} />}
      {!look.headscarf && <>
        <rect x="88" y="114" width="24" height="34" fill={skin.shade} />
        <path d="M88 122C94 131 106 131 112 122V131C106 136 94 136 88 131Z" fill={skin.line} opacity=".35" />
      </>}
      <path d={BODY} fill={`url(#${id}-top)`} />
      <TopDetails kind={look.top} dark={top.dark} light={top.light} />
      <path d="M30 168C40 152 60 146 80 143L120 143C140 146 160 152 170 168" fill="none" stroke="#fff" strokeOpacity=".14" strokeWidth="1.2" />
      {look.headscarf
        ? <><path d={SCARF_FRONT} fill={`url(#${id}-scarf)`} /><path d="M49 150C78 159 122 159 151 150" fill="none" stroke={SCARF.dark} strokeWidth="1.8" strokeLinecap="round" /></>
        : <><ellipse cx="64.5" cy="92" rx="4.6" ry="7.6" fill={skin.ear} /><ellipse cx="135.5" cy="92" rx="4.6" ry="7.6" fill={skin.ear} /></>}
      <path d={HEAD} fill={`url(#${id}-skin)`} />
      <Eye x={83} y={88} clipId={`${id}-eye-left`} gaze={gaze} />
      <Eye x={117} y={88} clipId={`${id}-eye-right`} gaze={gaze} />
      <path d="M74 78.5Q83 74.5 92 77.2M108 77.2Q117 74.5 126 78.5" fill="none" stroke="#4a3426" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M101.6 88.5C101.2 94 98.8 99 97.6 102.2C99.4 103.6 102 103.5 104.2 102.2" fill="none" stroke={skin.line} strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M91.5 112.3Q100.5 117.2 109.5 111.6" fill="none" stroke="#7a4636" strokeWidth="1.6" strokeLinecap="round" />
      <FacialHair kind={look.facialHair} color={hair} />
      {look.headscarf ? <path d={SCARF_FRAME} fill={SCARF.dark} /> : look.hair && <HairFront hair={look.hair} color={hair} />}
      <Glasses kind={look.glasses} />
      {look.headset && <Headset />}
    </g>
    <path d="M30 60A80 80 0 0 1 150 34" fill="none" stroke={`url(#${id}-sheen)`} strokeWidth="10" strokeLinecap="round" />
    <circle cx="100" cy="100" r="96.2" fill="none" stroke={`url(#${id}-rim)`} strokeWidth="1.8" />
    <circle cx="100" cy="100" r="97" fill="none" style={{ stroke: EDGE }} strokeWidth="1" />
  </svg>;
}

function Eye({ x, y, clipId, gaze }: { x: number; y: number; clipId: string; gaze: Gaze }) {
  const white = `M${x - 8.5} ${y}C${x - 5} ${y - 4.4} ${x + 5} ${y - 4.4} ${x + 8.5} ${y - 0.6}C${x + 5} ${y + 3.4} ${x - 5} ${y + 3.4} ${x - 8.5} ${y}Z`;
  return <>
    <clipPath id={clipId}><path d={white} /></clipPath>
    <path d={white} fill="#fff" />
    <g clipPath={`url(#${clipId})`}>
      <g style={{ transform: `translate(${gaze.x}px, ${gaze.y}px)`, transition: "transform .2s ease-out" }}>
        <circle cx={x + 0.4} cy={y - 0.3} r="3.5" fill="#4d3529" />
        <circle cx={x + 0.4} cy={y - 0.3} r="1.7" fill="#22160f" />
        <circle cx={x + 1.6} cy={y - 1.5} r="0.9" fill="#fff" />
      </g>
    </g>
    <path d={`M${x - 9.2} ${y + 0.4}C${x - 5} ${y - 4.9} ${x + 5} ${y - 4.9} ${x + 9.6} ${y - 1.2}`} fill="none" stroke="#3a2a21" strokeWidth="1.7" strokeLinecap="round" />
  </>;
}

function HairBack({ hair, color }: { hair: Look["hair"]; color: HairColor }) {
  if (hair === "parted") return <path d="M60 84C55 112 57 136 63 152L137 152C143 136 145 112 140 84Z" fill={color.dark} />;
  if (hair === "bun") return <>
    <path d="M131 90C136 98 138 104 136 110L124 112Z" fill={color.dark} />
    <circle cx="137" cy="113" r="10" fill={color.base} />
    <path d="M130 107Q137 103 144 108M129.5 115Q137 112 144.5 117" fill="none" stroke={color.shine} strokeWidth="1.2" strokeLinecap="round" opacity=".75" />
  </>;
  return null;
}

function HairFront({ hair, color }: { hair: NonNullable<Look["hair"]>; color: HairColor }) {
  return <>
    <path d={HAIR_FRONT[hair]} fill={color.base} />
    {hair === "curly"
      ? CURLS.map(([x, y, r]) => <g key={`${x}-${y}`}><circle cx={x} cy={y} r={r} fill={color.base} /><circle cx={x - r * 0.15} cy={y - r * 0.2} r={r * 0.48} fill={color.shine} opacity=".55" /></g>)
      : <path d={HAIR_SHINE[hair]} fill="none" stroke={color.shine} strokeWidth="1.6" strokeLinecap="round" opacity=".8" />}
  </>;
}

function FacialHair({ kind, color }: { kind: Look["facialHair"]; color: HairColor }) {
  if (kind === "beard") return <>
    <path d={BEARD} fill={color.base} />
    <path d={MUSTACHE} fill={color.dark} />
    <path d="M92 114.5Q100.5 118.5 109 114" fill="#f3e6dc" stroke="#7a4636" strokeWidth="1.2" strokeLinecap="round" />
  </>;
  if (kind === "stubble") return <path d={BEARD} fill={color.base} opacity=".28" />;
  if (kind === "mustache") return <path d={MUSTACHE} fill={color.base} />;
  return null;
}

function Glasses({ kind }: { kind: Look["glasses"] }) {
  if (kind === "rectangular") return <g fill="none" stroke="#5e5852" strokeWidth="1.7" strokeLinejoin="round">
    <rect x="72.5" y="81.5" width="21.5" height="13" rx="2.6" fill="#fff" fillOpacity=".1" />
    <rect x="106" y="81.5" width="21.5" height="13" rx="2.6" fill="#fff" fillOpacity=".1" />
    <path d="M94 86.5Q100 84.5 106 86.5M72.5 85.5L64.5 86.5M127.5 85.5L135.5 86.5" />
  </g>;
  if (kind === "round") return <g fill="none" stroke="#5c5f62" strokeWidth="1.9">
    <circle cx="83" cy="88" r="10.8" fill="#fff" fillOpacity=".1" />
    <circle cx="117" cy="88" r="10.8" fill="#fff" fillOpacity=".1" />
    <path d="M93.8 87Q100 84 106.2 87M72.2 86.5L64.5 86.5M127.8 86.5L135.5 86.5" />
  </g>;
  if (kind === "browline") return <g fill="none" strokeLinecap="round">
    <path d="M73 83C73 92 77 95 83 95C89 95 93.5 92 93.5 83M106.5 83C106.5 92 111 95 117 95C123 95 127 92 127 83" stroke="#6a625a" strokeWidth="1" />
    <path d="M72.5 82.6L94 82.6M106 82.6L127.5 82.6" stroke="#3b342e" strokeWidth="3.2" />
    <path d="M94 84Q100 82.5 106 84M72.5 83.5L64.5 85M127.5 83.5L135.5 85" stroke="#3b342e" strokeWidth="1.4" />
  </g>;
  return null;
}

function TopDetails({ kind, dark, light }: { kind: Look["top"]; dark: string; light: string }) {
  if (kind === "taupe") return <path d="M85.5 142.5C91 147.5 109 147.5 114.5 142.5" fill="none" style={{ stroke: dark }} strokeWidth="2.6" strokeLinecap="round" />;
  if (kind === "blazer") return <>
    <path d="M87 141.5L100 170L113 141.5Z" fill="#f3f0ea" />
    <path d="M87 141.5L94 152L100 146L106 152L113 141.5" fill="none" stroke="#dcd6cb" strokeWidth="1" />
    <path d="M80.5 143L100 186L93 190L72.5 146.5ZM119.5 143L100 186L107 190L127.5 146.5Z" style={{ fill: dark }} />
  </>;
  if (kind === "blouse") return <>
    <path d="M88 141.5L100 163L112 141.5Z" fill="#f4efe8" />
    <path d="M88 141.5L100 163L112 141.5" fill="none" style={{ stroke: dark }} strokeWidth="1.4" strokeLinejoin="round" />
  </>;
  if (kind === "hoodie") return <>
    <path d="M80 143.5C89 151 111 151 120 143.5" fill="none" style={{ stroke: dark }} strokeWidth="5.5" strokeLinecap="round" />
    <path d="M94.5 151V171M105.5 151V171" stroke="#eef1ea" strokeWidth="1.6" strokeLinecap="round" />
  </>;
  if (kind === "cardigan") return <>
    <path d="M89 142L100 166L111 142Z" fill="#f3efe7" />
    <path d="M89 142L100 166L111 142" fill="none" style={{ stroke: dark }} strokeWidth="1.5" strokeLinejoin="round" />
  </>;
  return <>
    <rect x="86" y="128" width="28" height="19" rx="5" style={{ fill: light }} />
    <path d="M88 135H112M88 140H112" style={{ stroke: dark }} strokeWidth="1.2" strokeLinecap="round" opacity=".7" />
  </>;
}

function Headset() {
  return <>
    <path d="M60.8 93C58 62 75.5 38.2 100 38.2C124.5 38.2 142 62 139.2 93" fill="none" stroke="#3f3e3b" strokeWidth="2.4" strokeLinecap="round" />
    <rect x="55.5" y="85" width="9.5" height="18" rx="4.4" fill="#4a4946" />
    <rect x="57" y="86.5" width="3" height="14" rx="1.5" fill="#6d6c68" />
    <path d="M61 102C62.5 112 74 117 87 114.6" fill="none" stroke="#3f3e3b" strokeWidth="1.8" strokeLinecap="round" />
    <ellipse cx="88.5" cy="114.3" rx="2.8" ry="2.1" fill="#2e2d2b" />
  </>;
}
