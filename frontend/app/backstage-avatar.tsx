"use client";

import { useEffect, useId, useRef, useState } from "react";

// How far the lamp turns either way from straight up, so it never points into its own stand.
const MAX_TILT = 120;

/** Backstage's spotlight. The lamp and its beam turn toward the cursor. */
export function BackstageAvatar({ size }: { size: number }) {
  const id = useId().replace(/\W/g, "");
  const ref = useRef<HTMLDivElement>(null);
  const [angle, setAngle] = useState(35);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    function follow(event: MouseEvent) {
      const box = ref.current!.getBoundingClientRect();
      // The lamp turns around its pivot, 56% of the way down the box.
      const pivotX = box.left + box.width / 2;
      const pivotY = box.top + box.height * 0.56;
      const target = (Math.atan2(event.clientX - pivotX, pivotY - event.clientY) * 180) / Math.PI;
      setAngle(Math.max(-MAX_TILT, Math.min(MAX_TILT, target)));
    }
    window.addEventListener("mousemove", follow);
    return () => window.removeEventListener("mousemove", follow);
  }, []);

  return <div ref={ref} className="backstage-avatar" style={{ width: size, height: size }} aria-hidden="true">
    <svg viewBox="0 0 100 100" width={size} height={size}>
      <defs>
        <linearGradient id={`${id}-beam`} x1="0" y1="1" x2="0" y2="0"><stop offset="0" stopColor="#f5bf68" stopOpacity=".8" /><stop offset="1" stopColor="#ffdd94" stopOpacity="0" /></linearGradient>
        <linearGradient id={`${id}-shell`} x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#c5d1b9" /><stop offset=".35" stopColor="#8ea58a" /><stop offset=".75" stopColor="#5c7860" /><stop offset="1" stopColor="#3f5444" /></linearGradient>
        <radialGradient id={`${id}-lens`} cx="45%" cy="40%" r="70%"><stop offset="0" stopColor="#fffdf0" /><stop offset=".55" stopColor="#ffe7a6" /><stop offset="1" stopColor="#e7a957" /></radialGradient>
        <radialGradient id={`${id}-base`} cx="40%" cy="30%" r="80%"><stop offset="0" stopColor="#a6b69a" /><stop offset="1" stopColor="#3f5444" /></radialGradient>
        <radialGradient id={`${id}-knob`} cx="35%" cy="30%" r="70%"><stop offset="0" stopColor="#f6e7d4" /><stop offset="1" stopColor="#9b6f52" /></radialGradient>
        <filter id={`${id}-blur`}><feGaussianBlur stdDeviation="2.5" /></filter>
        <filter id={`${id}-glow`} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="4" /></filter>
      </defs>
      <ellipse className="backstage-avatar-shadow" cx="50" cy="95" rx="22" ry="3.5" fill="#4b5e45" opacity=".25" filter={`url(#${id}-blur)`} />
      <g className="backstage-avatar-body">
        <rect x="47.5" y="58" width="5" height="31" rx="2" fill="#4a604c" />
        <ellipse cx="50" cy="89" rx="17" ry="5" fill={`url(#${id}-base)`} />
        <g style={{ transform: `rotate(${angle}deg)`, transformOrigin: "50px 56px", transition: "transform .7s cubic-bezier(.34,1.56,.64,1)" }}>
          <path d="M37 40 L63 40 L86 2 L14 2 Z" fill={`url(#${id}-beam)`} />
          <ellipse cx="50" cy="38" rx="16" ry="7" fill="#ffd98a" opacity=".75" filter={`url(#${id}-glow)`} />
          <rect x="37" y="40" width="26" height="26" rx="5" fill={`url(#${id}-shell)`} />
          <path d="M42 51H58M42 56H58M42 61H58" stroke="#3f5444" strokeOpacity=".45" strokeWidth="1.6" strokeLinecap="round" />
          <rect x="39.5" y="44" width="3.5" height="19" rx="1.75" fill="#fff" opacity=".35" />
          <ellipse cx="50" cy="40" rx="14" ry="5" fill="#b98652" />
          <ellipse cx="50" cy="40" rx="11.5" ry="3.8" fill={`url(#${id}-lens)`} />
        </g>
        <circle cx="50" cy="56" r="4" fill={`url(#${id}-knob)`} />
      </g>
    </svg>
  </div>;
}
