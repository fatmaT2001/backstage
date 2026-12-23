import { AudioLines, Mic, Send } from "lucide-react";
import { BackstageAvatar } from "./backstage-avatar";

/** The General Assistant's voice card and composer. Talking and sending stay off until the assistant exists. */
export function GeneralComposer({ draft, onDraftChange }: { draft: string; onDraftChange: (draft: string) => void }) {
  return <div className="composer-area">
    <div className="voice-card">
      <BackstageAvatar size={44} />
      <div className="voice-card-copy">
        <div className="voice-card-title">Say it out loud <span className="soon-tag">Soon</span></div>
        <p>Tell me who you want to practice with, in your own words.</p>
      </div>
      <button className="mic-button" disabled aria-label="Talk to Backstage" title="Talking opens soon"><Mic size={19} /></button>
      <div className="audio-mark" aria-hidden="true"><AudioLines size={19} /></div>
    </div>
    <div className="composer">
      <textarea dir="auto" rows={1} value={draft} onChange={(event) => onDraftChange(event.target.value)} aria-label="Message" placeholder="Describe a conversation you want to practice…" />
      <div className="composer-actions">
        <span className="composer-hint">Backstage builds your practice partner</span>
        <button className="send-button" disabled aria-label="Send" title="Sending opens soon"><Send size={15} /></button>
      </div>
    </div>
    <div className="composer-footnote"><span>Made for the moments that matter <span className="footnote-sparkle">✳</span></span></div>
  </div>;
}
