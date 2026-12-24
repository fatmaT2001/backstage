import { AudioLines, Send } from "lucide-react";
import { useState } from "react";
import { demoMode } from "@/lib/demo";
import type { FirstTurn } from "./app-shell";
import { VoiceControls } from "./general-call";

type Props = {
  draft: string;
  onDraftChange: (draft: string) => void;
  submit: (turn: FirstTurn) => Promise<void>;
  disabled?: boolean;
  onEndCall?: () => void;
};

export function GeneralComposer({ draft, onDraftChange, submit, disabled, onEndCall }: Props) {
  const [waiting, setWaiting] = useState(false);
  const locked = !!(disabled || waiting || demoMode);
  async function send(turn: FirstTurn) {
    if (locked || (turn.kind === "text" && !turn.content)) return;
    setWaiting(true);
    try { await submit(turn); }
    finally { setWaiting(false); }
  }
  return <div className="composer-area">
    {onEndCall && <VoiceControls onEnd={onEndCall} />}
    <form className="composer" onSubmit={event => {event.preventDefault(); send({kind:"text", content:draft.trim()});}}>
      <textarea dir="auto" rows={1} value={draft} onChange={(event) => onDraftChange(event.target.value)}
        onKeyDown={event => {
          if(event.key==="Enter" && !event.shiftKey && !event.nativeEvent.isComposing){
            event.preventDefault();
            event.currentTarget.form?.requestSubmit();
          }
        }} aria-label="Message" placeholder={onEndCall ? "Type a message during the call…" : "Describe a conversation you want to practice…"} />
      <div className="composer-actions">
        <span className="composer-hint">{demoMode ? "Chat and calls are off in preview" : onEndCall ? "Talk or type, whichever feels easier" : "Backstage builds your practice partner"}</span>
        {!onEndCall && <button type="button" className="talk-button" disabled={locked} onClick={() => send({kind:"voice"})}><AudioLines size={16} /> {waiting ? "One moment…" : "Talk to Backstage"}</button>}
        <button className="send-button" disabled={locked || !draft.trim()} aria-label="Send"><Send size={15} /></button>
      </div>
    </form>
    <div className="composer-footnote"><span>Made for the moments that matter <span className="footnote-sparkle">✳</span></span></div>
  </div>;
}
