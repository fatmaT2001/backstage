import type { TrainingSession } from "@/lib/api";

// The database allows five sessions per agent.
export const SESSIONS_PER_AGENT = 5;

const REPORT_WAIT_MS = 2 * 60 * 1000;

/** True for a session that ended in the last two minutes and has no report yet: the voice worker writes it right after the call. */
export function reportPending(session: TrainingSession) {
  return session.status !== "active" && session.report === null && session.ended_at !== null && Date.now() - new Date(session.ended_at).getTime() < REPORT_WAIT_MS;
}

/** How a session did, as lists show it. */
export function sessionScore(session: TrainingSession) {
  if (session.status === "active") return "In progress";
  if (session.report === null) return session.status === "abandoned" ? "Ended early" : reportPending(session) ? "Writing report…" : "No report yet";
  if (session.report.overall_score === null) return "Not assessed";
  return `${session.report.overall_score}/100`;
}

/** The best overall score of the agent's sessions, or null when none was assessed. */
export function personalBest(sessions: TrainingSession[]) {
  let best: number | null = null;
  for (const session of sessions) {
    const score = session.report?.overall_score ?? null;
    if (score !== null && (best === null || score > best)) best = score;
  }
  return best;
}
