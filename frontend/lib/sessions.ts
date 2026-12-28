import type { SessionSummary } from "@/lib/api";

// The database allows five sessions per agent.
export const SESSIONS_PER_AGENT = 5;

const REPORT_WAIT_MS = 2 * 60 * 1000;

/** True for a session that ended in the last two minutes and has no report yet: the voice worker writes it right after the call. */
export function reportPending(session: SessionSummary) {
  return session.status !== "active" && !session.has_report && session.ended_at !== null && Date.now() - new Date(session.ended_at).getTime() < REPORT_WAIT_MS;
}

/** How a session did, as lists show it. */
export function sessionScore(session: SessionSummary) {
  if (session.status === "active") return "In progress";
  if (!session.has_report) return session.status === "abandoned" ? "Ended early" : reportPending(session) ? "Writing report…" : "No report yet";
  if (session.overall_score === null) return "Not assessed";
  return `${session.overall_score}/100`;
}
