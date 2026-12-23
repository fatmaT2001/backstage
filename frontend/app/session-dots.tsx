import { SESSIONS_PER_AGENT } from "@/lib/sessions";

/** One dot per session slot, filled for each session used. */
export function SessionDots({ used }: { used: number }) {
  const dots = [];
  for (let slot = 1; slot <= SESSIONS_PER_AGENT; slot++) {
    dots.push(<span key={slot} className={slot <= used ? "dot dot-used" : "dot"} />);
  }
  return <div className="session-dots">
    <span className="dots" aria-hidden="true">{dots}</span>
    <span>{used}/{SESSIONS_PER_AGENT} sessions</span>
  </div>;
}
