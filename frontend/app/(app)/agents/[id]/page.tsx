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
import { PageTitle } from "../../../app-shell";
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
    <PageTitle back="/agents"><nav className="breadcrumb" aria-label="Breadcrumb"><Link href="/agents">My Agents</Link><ChevronRight size={14} aria-hidden="true" />{agent ? <span dir="auto" aria-current="page">{agent.name}</span> : failed ? null : <Skeleton className="skeleton-title" />}</nav></PageTitle>
    <div className="page-scroll"><div className="agent-details">
      {failed === "missing" && <p className="load-error" role="alert">This agent isn’t here anymore. <Link href="/agents">Back to My Agents</Link></p>}
      {failed === "error" && <p className="load-error" role="alert">Couldn’t load this agent. <button onClick={load}>Try again</button></p>}
      {!failed && (agent === null || sessions === null) && <div role="status" aria-label="Loading agent"><Skeleton className="skeleton-hero" /><Skeleton className="skeleton-panel" /></div>}

      {!failed && agent && sessions && <>
        <section className="agent-hero">
          <div className="agent-hero-face"><AgentAvatar name={agent.name} avatar={agent.avatar} size={128} /></div>
          <div className="agent-hero-copy">
            <h1 dir="auto">{agent.name}</h1>
            <p className="agent-hero-role" dir="auto">{agent.role}</p>
            <div className="agent-tags"><span>{agent.difficulty}</span><span dir="auto">{agent.language}</span></div>
          </div>
          <div className="agent-hero-actions">
            <div className="agent-hero-buttons">
              <button className="button-primary agent-start" onClick={startSession} disabled={!canStart} aria-busy={busy === "start"}><Mic size={18} /> Start session</button>
              <button className="round-button" onClick={() => setConfirmDelete(true)} aria-label="Delete agent" title="Delete agent"><Trash2 size={18} /></button>
            </div>
            <SessionDots used={sessions.length}>{limitReached ? "Challenge complete · all five sessions used" : `${sessions.length} of ${SESSIONS_PER_AGENT} sessions · ${demoMode ? "preview, no microphone" : "up to 10 min each"}`}</SessionDots>
          </div>
        </section>

        <div className="agent-columns">
          <section className="agent-brief">
            <h2 className="section-label">Scenario</h2>
            <p dir="auto">{agent.scenario}</p>
            <h2 className="section-label">Persona</h2>
            <p dir="auto">{agent.persona}</p>
            <h2 className="section-label">Training objectives</h2>
            <ol className="objectives">{agent.training_objectives.map((objective, index) => <li key={index} dir="auto">{objective.title}</li>)}</ol>
          </section>

          <section className="agent-sessions">
            <div className="sessions-heading"><h2>Sessions</h2><span>{sessions.length} of {SESSIONS_PER_AGENT}</span></div>
            {sessions.length === 0 ? <p className="empty-note">Your sessions with {agent.name} will show up here.</p>
              : <ul className="session-list">{sessions.map((session) => {
                const score = session.report?.overall_score ?? null;
                return <li key={session.id}><Link className="session-row" href={`/sessions/${session.id}`}>
                  <span className="session-row-copy">
                    <span className="session-row-title" dir="auto">{session.title}</span>
                    <span className="session-row-when">{dayLabel(session.started_at)}{session.duration_seconds !== null && ` · ${durationLabel(session.duration_seconds)}`}</span>
                  </span>
                  {score !== null ? <span className="session-row-score">{score}</span> : <span className="session-row-status">{sessionScore(session)}</span>}
                  <ChevronRight size={16} aria-hidden="true" />
                </Link></li>;
              })}</ul>}
          </section>
        </div>

        {confirmDelete && <ConfirmDialog title={`Delete ${agent.name}?`} body={`All sessions, reports and transcripts with ${agent.name} will be deleted too. This can’t be undone.`} confirmLabel="Delete Agent" busy={busy === "delete"} onConfirm={deleteAgent} onCancel={() => setConfirmDelete(false)} />}
        {call && <PracticeCall agent={agent} session={call} voice={voice} ending={busy === "end"} onEnd={endSession} />}
      </>}
    </div></div>
  </>;
}
