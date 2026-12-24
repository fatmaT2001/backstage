import type { ReactNode } from "react";
import { SESSIONS_PER_AGENT } from "@/lib/sessions";

/** One dot per session slot, filled for each session used, followed by `children` as the label. */
export function SessionDots({ used, children }: { used: number; children: ReactNode }) {
  const dots = [];
  for (let slot = 1; slot <= SESSIONS_PER_AGENT; slot++) {
    dots.push(<span key={slot} className={slot <= used ? "dot dot-used" : "dot"} />);
  }
  return <div className="session-dots">
    <span className="dots" aria-hidden="true">{dots}</span>
    <span>{children}</span>
  </div>;
}
