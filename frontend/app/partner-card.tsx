import Link from "next/link";
import { ArrowRight } from "lucide-react";
import type { AgentCard } from "@/lib/api";
import { AgentAvatar } from "./agent-avatar";
import "./partner-card.css";

/** The partner a reply proposed or created. A plan offers Create only through `onCreate`; a created partner links to its page. */
export function PartnerCard({ card, onCreate }: { card: AgentCard; onCreate?: () => void }) {
  return <div className="partner-card">
    <div className="partner-card-head">
      <AgentAvatar name={card.name} avatar={card.avatar} size={44} />
      <div><h3 dir="auto">{card.name}</h3><p className="partner-card-role" dir="auto">{card.role}</p></div>
    </div>
    <div className="partner-card-tags"><span className="capitalize">{card.difficulty}</span><span dir="auto">{card.language}</span></div>
    <p className="partner-card-text" dir="auto">{card.scenario}</p>
    <details><summary>About {card.name}</summary><p className="partner-card-text" dir="auto">{card.persona}</p></details>
    <h4 className="section-label">Training objectives</h4>
    <ol>{card.training_objectives.map((objective, index) => <li key={index} dir="auto">{objective.title}</li>)}</ol>
    {card.status === "created" && card.agent_id
      ? <Link className="button-primary" href={`/agents/${card.agent_id}`}>Go to the agent <ArrowRight size={15} /></Link>
      : onCreate && <button type="button" className="button-primary" onClick={onCreate}>Create {card.name}</button>}
  </div>;
}
