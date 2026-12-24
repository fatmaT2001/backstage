"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Plus } from "lucide-react";
import { api, describeError, type Agent, type List, type TrainingSession } from "@/lib/api";
import { personalBest, SESSIONS_PER_AGENT } from "@/lib/sessions";
import { AgentAvatar } from "../../agent-avatar";
import { Topbar } from "../../app-shell";
import { BackstageAvatar } from "../../backstage-avatar";
import { SessionDots } from "../../session-dots";
import { Skeleton } from "../../skeleton";
import { useToast } from "../../toast";

// The database allows five agents per user.
const AGENTS_PER_USER = 5;

type AgentWithSessions = { agent: Agent; sessions: TrainingSession[] };

export default function MyAgents() {
  const notify = useToast();
  // null while loading.
  const [rows, setRows] = useState<AgentWithSessions[] | null>(null);
  const [failed, setFailed] = useState(false);

  async function load() {
    setFailed(false);
    setRows(null);
    try {
      const agents = (await api<List<Agent>>("/api/agents")).items;
      const sessionLists = await Promise.all(agents.map((agent) => api<List<TrainingSession>>(`/api/agents/${agent.id}/sessions`)));
      setRows(agents.map((agent, index) => ({ agent, sessions: sessionLists[index].items })));
    } catch (error) {
      setFailed(true);
      notify(describeError(error, "Couldn’t load your agents."));
    }
  }

  useEffect(() => {
    load();
  }, []);

  return <>
    <Topbar>My Agents</Topbar>
    <div className="page-scroll"><div className="agents">
      <div className="page-heading">
        <h1>My agents</h1>
        <p>Practice partners Backstage made for you{rows && rows.length > 0 && <> · {rows.length} of {AGENTS_PER_USER}</>}</p>
      </div>

      {failed && <p className="load-error" role="alert">Couldn’t load your agents. <button onClick={load}>Try again</button></p>}
      {rows === null && !failed && <div className="agent-grid" role="status" aria-label="Loading agents"><Skeleton className="skeleton-card" /><Skeleton className="skeleton-card" /></div>}
      {rows?.length === 0 && <div className="empty-state">
        <BackstageAvatar size={96} />
        <h2>No agents yet</h2>
        <p>Tell the General Assistant who you’d like to practice with, and it will create an agent here. You can have up to five.</p>
        <Link className="button-quiet" href="/">Go to the assistant <ArrowUpRight size={15} /></Link>
      </div>}

      {rows && rows.length > 0 && <ul className="agent-grid">{rows.map(({ agent, sessions }) => {
        const best = personalBest(sessions);
        return <li key={agent.id}><Link className="agent-card" href={`/agents/${agent.id}`}>
          <span className={`difficulty difficulty-${agent.difficulty}`}>{agent.difficulty}</span>
          <div className="agent-card-face"><AgentAvatar name={agent.name} avatar={agent.avatar} size={112} /></div>
          <h2 dir="auto">{agent.name}</h2>
          <p className="agent-card-role" dir="auto">{agent.role}</p>
          <p className="agent-card-scenario" dir="auto">{agent.scenario}</p>
          <div className="agent-card-progress">
            <SessionDots used={sessions.length}>{sessions.length}/{SESSIONS_PER_AGENT}</SessionDots>
            {best !== null && <p className="agent-card-best">Best <strong>{best}</strong></p>}
          </div>
        </Link></li>;
      })}
        {rows.length < AGENTS_PER_USER && <li><Link className="agent-slot" href="/">
          <span className="agent-slot-plus" aria-hidden="true"><Plus size={24} /></span>
          <h2>Room for {AGENTS_PER_USER - rows.length} more</h2>
          <p>Tell Backstage who you want to practice with.</p>
          <span className="button-quiet">Go to Backstage</span>
        </Link></li>}
      </ul>}
      {rows && rows.length >= AGENTS_PER_USER && <p className="empty-note">That’s five agents, the most at once. Delete one to make room for another.</p>}
    </div></div>
  </>;
}
