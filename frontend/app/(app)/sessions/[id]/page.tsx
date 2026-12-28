"use client";

import { useEffect, useState, type KeyboardEvent } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowUp, Check, ChevronRight } from "lucide-react";
import { api, ApiError, type SessionDetails } from "@/lib/api";
import { reportPending, sessionScore } from "@/lib/sessions";
import { dayLabel, durationLabel } from "@/lib/time";
import { AgentAvatar } from "../../../agent-avatar";
import { PageTitle } from "../../../app-shell";
import { Skeleton } from "../../../skeleton";
import { Transcript } from "../../../transcript";

type Tab = "report" | "transcript";

export default function SessionPage() {
  const { id } = useParams<{ id: string }>();
  // null while loading.
  const [session, setSession] = useState<SessionDetails | null>(null);
  const [failed, setFailed] = useState<"missing" | "error" | null>(null);
  const [tab, setTab] = useState<Tab>("report");

  async function load() {
    setFailed(null);
    try {
      setSession(await api<SessionDetails>(`/api/sessions/${id}`));
    } catch (error) {
      setFailed(error instanceof ApiError && error.status === 404 ? "missing" : "error");
    }
  }

  useEffect(() => {
    load();
  }, [id]);

  const waitingForReport = session !== null && reportPending(session);
  useEffect(() => {
    if (!waitingForReport) return;
    const timer = setInterval(async () => {
      try {
        setSession(await api<SessionDetails>(`/api/sessions/${id}`));
      } catch {}
    }, 4000);
    return () => clearInterval(timer);
  }, [waitingForReport, id]);

  function switchTab(event: KeyboardEvent) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const next = tab === "report" ? "transcript" : "report";
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  const agent = session?.agent ?? null;
  const report = session?.report ?? null;

  return <>
    <PageTitle back={agent ? `/agents/${agent.id}` : "/agents"}><nav className="breadcrumb" aria-label="Breadcrumb">
      <Link href="/agents">My Agents</Link><ChevronRight size={14} aria-hidden="true" />
      {agent && session ? <><Link href={`/agents/${agent.id}`} dir="auto">{agent.name}</Link><ChevronRight size={14} aria-hidden="true" /><span dir="auto" aria-current="page">{session.title}</span></> : failed ? null : <Skeleton className="skeleton-title" />}
    </nav></PageTitle>
    <div className="page-scroll"><div className="session-details">
      {failed === "missing" && <p className="load-error" role="alert">This session isn’t here anymore. <Link href="/agents">Back to My Agents</Link></p>}
      {failed === "error" && <p className="load-error" role="alert">Couldn’t load this session. <button onClick={load}>Try again</button></p>}
      {!failed && session === null && <div role="status" aria-label="Loading session"><Skeleton className="skeleton-line skeleton-line-short" /><Skeleton className="skeleton-heading" /><Skeleton className="skeleton-panel" /></div>}

      {!failed && session && agent && <>
        <div className="session-heading">
          <div>
            <h1 dir="auto">{session.title}</h1>
            <p>{dayLabel(session.started_at)}{session.duration_seconds !== null && ` · ${durationLabel(session.duration_seconds)}`}</p>
          </div>
          <span className="session-score">{sessionScore(session)}</span>
        </div>

        <div className="tabs" role="tablist" aria-label="Session" onKeyDown={switchTab}>
          <button id="tab-report" role="tab" aria-selected={tab === "report"} aria-controls="session-panel" tabIndex={tab === "report" ? 0 : -1} onClick={() => setTab("report")}>Report</button>
          <button id="tab-transcript" role="tab" aria-selected={tab === "transcript"} aria-controls="session-panel" tabIndex={tab === "transcript" ? 0 : -1} onClick={() => setTab("transcript")}>Transcript</button>
        </div>

        <section id="session-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="session-panel">
          {tab === "report" && (session.status === "active" ? <p className="empty-note">This session is still in progress. The report comes after it ends.</p>
            : report === null ? <p className="empty-note" role="status">{waitingForReport ? "Writing your report…" : session.status === "abandoned" ? "Nothing was said in this session, so there’s no report." : "No report for this session."}</p>
            : <div className="report">
              <div className="report-overall">
                <span className="report-score">{report.overall_score === null ? "Not assessed" : <>{report.overall_score}<small>/100</small></>}</span>
                {report.overall_score === null && <p>None of the objectives came up in this session, so there’s no overall score.</p>}
              </div>
              <p className="report-summary" dir="auto">{report.summary}</p>
              <ul className="assessments">{report.training_objectives.map((objective, index) => <li key={index} className="assessment">
                <div className="assessment-heading"><h3 dir="auto">{objective.title}</h3><span>{objective.score === null ? "Not assessed" : `${objective.score}/100`}</span></div>
                {objective.score !== null && <div className="score-bar" aria-hidden="true"><span style={{ width: `${objective.score}%` }} /></div>}
                {objective.what_worked && <div className="point point-good"><div className="point-label"><Check size={13} aria-hidden="true" /> What worked</div><p dir="auto">{objective.what_worked}</p></div>}
                {objective.what_to_improve && <div className="point point-bad"><div className="point-label"><ArrowUp size={13} aria-hidden="true" /> What to improve</div><p dir="auto">{objective.what_to_improve}</p></div>}
                {objective.you_said && objective.try_instead && <dl className="rephrase">
                  <dt>You said</dt><dd className="rephrase-said" dir="auto">“{objective.you_said}”</dd>
                  <dt>Try</dt><dd className="rephrase-try" dir="auto">“{objective.try_instead}”</dd>
                </dl>}
                {!objective.what_worked && !objective.what_to_improve && <p>This didn’t come up in the session.</p>}
              </li>)}</ul>
              {report.recommendations.length > 0 && <section className="recommendations" aria-labelledby="recommendations-title">
                <h2 id="recommendations-title" className="section-label">Recommendations</h2>
                <ol>{report.recommendations.map((recommendation, index) => <li key={index} dir="auto">{recommendation}</li>)}</ol>
              </section>}
            </div>)}

          {tab === "transcript" && (session.messages.length === 0 ? <p className="empty-note">Nothing was said in this session.</p>
            : <Transcript messages={session.messages} speaker={agent.name} avatar={<AgentAvatar name={agent.name} avatar={agent.avatar} size={30} />} />)}
        </section>
      </>}
    </div></div>
  </>;
}
