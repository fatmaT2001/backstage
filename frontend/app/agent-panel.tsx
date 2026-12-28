"use client";

import { useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { Mic, Trash2, X } from "lucide-react";
import { api, describeError, type AgentCard } from "@/lib/api";
import { removeAgent } from "@/lib/queries";
import { AgentAvatar } from "./agent-avatar";
import { ConfirmDialog } from "./dialog";
import { useToast } from "./toast";
import "./agent-panel.css";

const done: Record<AgentCard["status"], string> = { created: "Created", updated: "Updated", deleted: "Deleted" };

/** One line in the chat for each change a tool made. It opens the partner, unless it was deleted. */
export function CardLine({ card, onOpen }: { card: AgentCard; onOpen: (card: AgentCard) => void }) {
  const label = <><AgentAvatar name={card.name} avatar={card.avatar} size={22} /><span dir="auto">{done[card.status]} {card.name}</span></>;
  return card.status === "deleted"
    ? <p className="card-line">{label}</p>
    : <button type="button" className="card-line" onClick={() => onOpen(card)}>{label}</button>;
}

/** The conversation's partner, read-only: it changes by talking. On a phone it is a sheet that `open` shows. */
export function AgentPanel({ card, open, onClose, onDeleted }: { card: AgentCard; open: boolean; onClose: () => void; onDeleted: () => void }) {
  const notify = useToast();
  const queryClient = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  async function deleteAgent() {
    setDeleting(true);
    try {
      await api(`/api/agents/${card.agent_id}`, { method: "DELETE" });
      removeAgent(queryClient, card.agent_id);
      onDeleted();
    } catch (error) {
      notify(describeError(error, "Couldn’t delete the agent."));
    } finally {
      setDeleting(false);
      setConfirmDelete(false);
    }
  }

  return <aside className={`agent-panel${open ? " agent-panel-open" : ""}`} aria-label={`Partner: ${card.name}`}>
    <button type="button" className="voice-control agent-panel-close" onClick={onClose} aria-label="Close"><X size={17} /></button>
    <div className="agent-panel-head">
      <AgentAvatar name={card.name} avatar={card.avatar} size={64} />
      <div><h2 dir="auto">{card.name}</h2><p className="agent-panel-role" dir="auto">{card.role}</p></div>
    </div>
    <div className="agent-panel-tags"><span className="capitalize">{card.difficulty}</span><span dir="auto">{card.language}</span></div>
    <h3 className="section-label">Scenario</h3>
    <p className="agent-panel-text" dir="auto">{card.scenario}</p>
    <h3 className="section-label">Persona</h3>
    <p className="agent-panel-text" dir="auto">{card.persona}</p>
    <h3 className="section-label">Training objectives</h3>
    <ol>{card.training_objectives.map((objective, index) => <li key={index} dir="auto">{objective.title}</li>)}</ol>
    <div className="agent-panel-actions">
      <Link className="button-primary" href={`/agents/${card.agent_id}`}><Mic size={16} /> Practice</Link>
      <button type="button" className="round-button" onClick={() => setConfirmDelete(true)} aria-label="Delete agent" title="Delete agent"><Trash2 size={18} /></button>
    </div>
    {confirmDelete && <ConfirmDialog title={`Delete ${card.name}?`} body={`All sessions, reports and transcripts with ${card.name} will be deleted too. This can’t be undone.`} confirmLabel="Delete Agent" busy={deleting} onConfirm={deleteAgent} onCancel={() => setConfirmDelete(false)} />}
  </aside>;
}
