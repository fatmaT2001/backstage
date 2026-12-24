"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ChevronRight, Mic, Trash2 } from "lucide-react";
import { api, ApiError, describeError, type Agent, type List, type TrainingSession } from "@/lib/api";
import { demoMode } from "@/lib/demo";
import { reportPending, SESSIONS_PER_AGENT, sessionScore } from "@/lib/sessions";
import { dayLabel, durationLabel } from "@/lib/time";
import { AgentAvatar } from "../../../agent-avatar";
import { Topbar } from "../../../app-shell";
import { ConfirmDialog } from "../../../dialog";
import type { VoiceConnection } from "../../../general-call";
import { PracticeCall } from "../../../practice-call";
import { SessionDots } from "../../../session-dots";
import { Skeleton } from "../../../skeleton";
import { useToast } from "../../../toast";

export default function AgentDetails() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const notify = useToast();
  // null while loading.
  const [agent, setAgent] = useState<Agent | null>(null);
  const [sessions, setSessions] = useState<TrainingSession[] | null>(null);
  const [failed, setFailed] = useState<"missing" | "error" | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState<"start" | "end" | "delete" | null>(null);
  // The session whose call is on screen.
  const [call, setCall] = useState<TrainingSession | null>(null);
  const [voice, setVoice] = useState<VoiceConnection | null>(null);

  async function load() {
    setFailed(null);
    try {
      const [loadedAgent, list] = await Promise.all([api<Agent>(`/api/agents/${id}`), api<List<TrainingSession>>(`/api/agents/${id}/sessions`)]);
      setAgent(loadedAgent);
      setSessions(list.items);
    } catch (error) {
      setFailed(error instanceof ApiError && error.status === 404 ? "missing" : "error");
    }
  }

  useEffect(() => {
    load();
  }, [id]);

  const waitingForReport = sessions?.some(reportPending) ?? false;
  useEffect(() => {
    if (!waitingForReport) return;
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [waitingForReport, id]);

  async function startSession() {
    if (!demoMode && !navigator.mediaDevices?.getUserMedia) {
      notify("Microphone access requires HTTPS or localhost.");
      return;
    }
    setBusy("start");
    try {
      const started = await api<TrainingSession & { voice?: VoiceConnection }>(`/api/agents/${id}/sessions`, { method: "POST" });
      setVoice(started.voice ?? null);
      setCall(started);
    } catch (error) {
      notify(describeError(error, "Couldn’t start the session."));
      await load();
    } finally {
      setBusy(null);
    }
  }

  async function endSession() {
    if (!call || busy === "end") return;
    setBusy("end");
    try {
      await api(`/api/sessions/${call.id}/end`, { method: "POST" });
    } catch (error) {
      notify(describeError(error, "Couldn’t end the session."));
    } finally {
      setCall(null);
      setVoice(null);
      setBusy(null);
    }
    await load();
  }

  async function deleteAgent() {
    setBusy("delete");
    try {
      await api(`/api/agents/${id}`, { method: "DELETE" });
      router.push("/agents");
    } catch (error) {
      notify(describeError(error, "Couldn’t delete the agent."));
      setBusy(null);
    }
  }

  const limitReached = sessions !== null && sessions.length >= SESSIONS_PER_AGENT;
  const canStart = !limitReached;

  return <>
    <Topbar><nav className="breadcrumb" aria-label="Breadcrumb"><Link href="/agents">My Agents</Link><ChevronRight size={14} aria-hidden="true" />{agent ? <span dir="auto" aria-current="page">{agent.name}</span> : failed ? null : <Skeleton className="skeleton-title" />}</nav></Topbar>
    <div className="page-scroll"><div className="agent-details">
      {failed === "missing" && <p className="load-error" role="alert">This agent isn’t here anymore. <Link href="/agents">Back to My Agents</Link></p>}
      {failed === "error" && <p className="load-error" role="alert">Couldn’t load this agent. <button onClick={load}>Try again</button></p>}
      {!failed && (agent === null || sessions === null) && <div role="status" aria-label="Loading agent"><Skeleton className="skeleton-heading" /><Skeleton className="skeleton-line" /><Skeleton className="skeleton-line skeleton-line-short" /><Skeleton className="skeleton-panel" /></div>}

      {!failed && agent && sessions && <>
        <div className="agent-identity">
          <AgentAvatar name={agent.name} size={72} />
          <div>
            <h1 dir="auto">{agent.name}</h1>
            <p dir="auto">{agent.role} · <span className="capitalize">{agent.difficulty}</span> · {agent.language}</p>
          </div>
        </div>

        <div className="agent-columns">
          <section className="agent-brief">
            <h2 className="section-label">Scenario</h2>
            <p dir="auto">{agent.scenario}</p>
            <h2 className="section-label">Persona</h2>
            <p dir="auto">{agent.persona}</p>
            <h2 className="section-label">Training objectives</h2>
            <ol className="objectives">{agent.training_objectives.map((objective, index) => <li key={index} dir="auto">{objective.title}</li>)}</ol>
            <div className="agent-actions">
              <button className="button-primary" onClick={startSession} disabled={!canStart} aria-busy={busy === "start"}><Mic size={16} /> Start New Session</button>
              <button className="button-danger-quiet" onClick={() => setConfirmDelete(true)}><Trash2 size={15} /> Delete Agent</button>
            </div>
            <p className="start-note">{limitReached ? "✦ Challenge complete. You’ve used all five sessions with this agent." : demoMode ? "Preview: no microphone. The session saves without a report." : "A voice call of up to ten minutes. Your report comes right after it."}</p>
          </section>

          <section className="agent-sessions">
            <div className="sessions-heading"><h2>Sessions</h2><SessionDots used={sessions.length} /></div>
            {sessions.length === 0 ? <p className="empty-note">Your sessions with {agent.name} will show up here.</p>
              : <ul className="session-list">{sessions.map((session) => <li key={session.id}><Link className="session-row" href={`/sessions/${session.id}`}>
                <span className="session-row-title" dir="auto">{session.title}</span>
                <span className="session-row-when">{dayLabel(session.started_at)}{session.duration_seconds !== null && ` · ${durationLabel(session.duration_seconds)}`}</span>
                <span className="session-row-score">{sessionScore(session)}</span>
                <ChevronRight size={16} aria-hidden="true" />
              </Link></li>)}</ul>}
          </section>
        </div>

        {confirmDelete && <ConfirmDialog title={`Delete ${agent.name}?`} body={`All sessions, reports and transcripts with ${agent.name} will be deleted too. This can’t be undone.`} confirmLabel="Delete Agent" busy={busy === "delete"} onConfirm={deleteAgent} onCancel={() => setConfirmDelete(false)} />}
        {call && <PracticeCall agent={agent} session={call} voice={voice} ending={busy === "end"} onEnd={endSession} />}
      </>}
    </div></div>
  </>;
}
