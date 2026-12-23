const PALETTES = [
  { background: "#e4ebdc", shirt: "#6a886f" },
  { background: "#f6e3cf", shirt: "#b9805a" },
  { background: "#e6e1f0", shirt: "#7d7499" },
  { background: "#dcebea", shirt: "#4f7f7a" },
  { background: "#f3dfe0", shirt: "#a8676d" },
];

/** A pastel portrait for a training agent. The name picks the colours and hair, so an agent always looks the same. */
export function AgentAvatar({ name, size = 56 }: { name: string; size?: number }) {
  let seed = 0;
  for (const character of name) seed += character.charCodeAt(0);
  const palette = PALETTES[seed % PALETTES.length];
  const longHair = seed % 2 === 1;
  return <svg className="agent-avatar" width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
    <circle cx="32" cy="32" r="32" fill={palette.background} />
    {longHair && <path d="M18 36c0-13 6-21 14-21s14 8 14 21v12H18z" fill="#4a3a30" />}
    <path d="M12 64c1-11 9-17 20-17s19 6 20 17z" fill={palette.shirt} />
    <rect x="28" y="38" width="8" height="10" rx="3" fill="#d9a47c" />
    <ellipse cx="32" cy="30" rx="11" ry="12.5" fill="#e8b78f" />
    <path d={longHair ? "M21 29c1-9 5-13 11-13s10 4 11 13c-4-5-17-5-22 0z" : "M21 28c0-9 5-14 11-14s11 5 11 14c-3-4-7-6-11-6s-8 2-11 6z"} fill="#4a3a30" />
    <circle cx="28" cy="31" r="1.3" fill="#3a2c25" />
    <circle cx="36" cy="31" r="1.3" fill="#3a2c25" />
    <path d="M29 36q3 2.5 6 0" fill="none" stroke="#a0644a" strokeWidth="1.4" strokeLinecap="round" />
  </svg>;
}
