import { AudioLines, Mic, Send } from "lucide-react";
import { BackstageAvatar } from "./backstage-avatar";
import { useState } from "react";
import { demoMode } from "@/lib/demo";
import type { FirstTurn } from "./app-shell";
import { GeneralCall, type VoiceConnection } from "./general-call";

type Props = {
  draft: string;
  onDraftChange: (draft: string) => void;
  submit: (turn: FirstTurn) => Promise<void>;
  disabled?: boolean;
  call?: { connection: VoiceConnection; refresh: () => void; end: (reason?: string) => void };
};

export function GeneralComposer({ draft, onDraftChange, submit, disabled, call }: Props) {
  const [waiting, setWaiting] = useState(false);
  const locked = !!(disabled || waiting || call || demoMode);
  async function send(turn: FirstTurn) {
    if (locked || (turn.kind === "text" && !turn.content)) return;
    setWaiting(true);
    try { await submit(turn); }
    finally { setWaiting(false); }
  }
  return <div className="composer-area">
    {call ? <GeneralCall {...call} /> : <div className="voice-card">
      <BackstageAvatar size={44} />
      <div className="voice-card-copy">
        <div className="voice-card-title">{waiting ? "One moment…" : "Say it out loud"}</div>
        <p>Tell me who you want to practice with, in your own words.</p>
      </div>
      <button className="mic-button" disabled={locked} aria-label="Talk to Backstage" onClick={() => send({kind:"voice"})}><Mic size={19} /></button>
      <div className="audio-mark" aria-hidden="true"><AudioLines size={19} /></div>
    </div>}
    <form className="composer" onSubmit={event => {event.preventDefault(); send({kind:"text", content:draft.trim()});}}>
      <textarea dir="auto" rows={1} value={draft} disabled={!!call} onChange={(event) => onDraftChange(event.target.value)}
        onKeyDown={event => {
          if(event.key==="Enter" && !event.shiftKey && !event.nativeEvent.isComposing){
            event.preventDefault();
            event.currentTarget.form?.requestSubmit();
          }
        }} aria-label="Message" placeholder="Describe a conversation you want to practice…" />
      <div className="composer-actions">
        <span className="composer-hint">{demoMode ? "Chat and calls are off in preview" : call ? "End the call to type a message" : "Backstage builds your practice partner"}</span>
        <button className="send-button" disabled={locked || !draft.trim()} aria-label="Send"><Send size={15} /></button>
      </div>
    </form>
    <div className="composer-footnote"><span>Made for the moments that matter <span className="footnote-sparkle">✳</span></span></div>
  </div>;
}
