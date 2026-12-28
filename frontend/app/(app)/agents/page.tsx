"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Plus } from "lucide-react";
import { describeError } from "@/lib/api";
import { loadFailure, preloadAgent, queries } from "@/lib/queries";
import { SESSIONS_PER_AGENT } from "@/lib/sessions";
import { AgentAvatar } from "../../agent-avatar";
import { BackstageAvatar } from "../../backstage-avatar";
import { SessionDots } from "../../session-dots";
import { Skeleton } from "../../skeleton";
import { useToast } from "../../toast";

// The database allows five agents per user.
const AGENTS_PER_USER = 5;

export default function MyAgents() {
  const notify = useToast();
  const queryClient = useQueryClient();
  const { data: agents, error, refetch } = useQuery(queries.agents());
  const failed = loadFailure(error, agents) !== null;

  useEffect(() => {
    if (failed) notify(describeError(error, "Couldn’t load your agents."));
  }, [failed]);

  return <>
    <div className="page-scroll"><div className="agents">
      <div className="page-heading">
        <h1>My agents</h1>
        <p>Practice partners Backstage made for you{agents && agents.length > 0 && <> · {agents.length} of {AGENTS_PER_USER}</>}</p>
      </div>

      {failed && <p className="load-error" role="alert">Couldn’t load your agents. <button onClick={() => refetch()}>Try again</button></p>}
      {!agents && !failed && <div className="agent-grid" role="status" aria-label="Loading agents"><Skeleton className="skeleton-card" /><Skeleton className="skeleton-card" /></div>}
      {agents?.length === 0 && <div className="empty-state">
        <BackstageAvatar size={96} />
        <h2>No agents yet</h2>
        <p>Tell the General Assistant who you’d like to practice with, and it will create an agent here. You can have up to five.</p>
        <Link className="button-quiet" href="/">Go to the assistant <ArrowUpRight size={15} /></Link>
      </div>}

      {agents && agents.length > 0 && <ul className="agent-grid">{agents.map((agent) => <li key={agent.id}><Link className="agent-card" href={`/agents/${agent.id}`} onMouseEnter={() => preloadAgent(queryClient, agent.id)}>
          <span className={`difficulty difficulty-${agent.difficulty}`}>{agent.difficulty}</span>
          <div className="agent-card-face"><AgentAvatar name={agent.name} avatar={agent.avatar} size={112} /></div>
          <h2 dir="auto">{agent.name}</h2>
          <p className="agent-card-role" dir="auto">{agent.role}</p>
          <p className="agent-card-scenario" dir="auto">{agent.scenario}</p>
          <div className="agent-card-progress">
            <SessionDots used={agent.session_count}>{agent.session_count}/{SESSIONS_PER_AGENT}</SessionDots>
            {agent.best_score !== null && <p className="agent-card-best">Best <strong>{agent.best_score}</strong></p>}
          </div>
        </Link></li>)}
        {agents.length < AGENTS_PER_USER && <li><Link className="agent-slot" href="/">
          <span className="agent-slot-plus" aria-hidden="true"><Plus size={24} /></span>
          <h2>Room for {AGENTS_PER_USER - agents.length} more</h2>
          <p>Tell Backstage who you want to practice with.</p>
          <span className="button-quiet">Go to Backstage</span>
        </Link></li>}
      </ul>}
      {agents && agents.length >= AGENTS_PER_USER && <p className="empty-note">That’s five agents, the most at once. Delete one to make room for another.</p>}
    </div></div>
  </>;
}
