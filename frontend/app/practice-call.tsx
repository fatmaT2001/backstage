"use client";

import { useEffect, useState } from "react";
import { PhoneOff } from "lucide-react";
import type { Agent, TrainingSession } from "@/lib/api";
import { clock } from "@/lib/time";
import { AgentAvatar } from "./agent-avatar";
import { Dialog } from "./dialog";

// A session runs at most ten minutes; the agent starts wrapping up with one minute left.
const LIMIT_SECONDS = 10 * 60;
const WRAP_UP_SECONDS = LIMIT_SECONDS - 60;

/** The full-screen call for a session. Only preview mode opens it: no microphone connects until the Role-playing Agent exists. */
export function PracticeCall({ agent, session, ending, onEnd }: { agent: Agent; session: TrainingSession; ending: boolean; onEnd: () => void }) {
  const [elapsed, setElapsed] = useState(0);
  const startedAt = new Date(session.started_at).getTime();

  useEffect(() => {
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - startedAt) / 1000)), 500);
    return () => clearInterval(timer);
  }, [startedAt]);

  useEffect(() => {
    if (elapsed >= LIMIT_SECONDS && !ending) onEnd();
  }, [elapsed, ending, onEnd]);

  return <Dialog label={`Practice session with ${agent.name}`} className="call" onClose={onEnd}>
    <div className="call-stage">
      <p className="call-badge">Preview · microphone off</p>
      <AgentAvatar name={agent.name} size={128} />
      <h2 dir="auto">{agent.name}</h2>
      <p className="call-role" dir="auto">{agent.role}</p>
      <p className="call-breath">Take a breath. It’s just practice.</p>
      <p className="call-timer"><span>{clock(Math.min(elapsed, LIMIT_SECONDS))}</span> / {clock(LIMIT_SECONDS)}</p>
      <p className="call-wrap-up" role="status">{elapsed >= WRAP_UP_SECONDS ? "One minute left." : ""}</p>
      <button type="button" className="button-danger call-end" onClick={onEnd} aria-busy={ending}><PhoneOff size={17} /> End session</button>
    </div>
  </Dialog>;
}
