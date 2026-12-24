"use client";

import { useEffect, useState, type RefObject } from "react";
import { useDataChannel, useLocalParticipant, useTranscriptions, useVoiceAssistant } from "@livekit/components-react";
import { Mic, MicOff, PhoneOff } from "lucide-react";
import type { AgentCard } from "@/lib/api";
import { messageTime } from "@/lib/time";
import { toolStatus } from "@/lib/tool-status";
import { CardLine } from "./agent-panel";
import { BackstageAvatar } from "./backstage-avatar";
import { useToast } from "./toast";

export type VoiceConnection = { url: string; token: string };
export type TypedLine = { text: string; at: number };
export type CallLine = { role: "user" | "assistant"; text: string; at: number; card?: AgentCard };

export const micError = "Can’t use your microphone. Check browser permissions and try again.";

const stateLabel: Record<string, string> = {
  listening: "I’m listening",
  thinking: "Thinking",
  speaking: "Speaking",
};

export function VoiceControls({ onEnd }: { onEnd: () => void }) {
  const { state } = useVoiceAssistant();
  const { localParticipant, isMicrophoneEnabled } = useLocalParticipant();
  const notify = useToast();
  const label = stateLabel[state] ?? "Connecting…";

  async function toggleMicrophone() {
    try {
      await localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled);
    } catch {
      notify(micError);
    }
  }

  return <div className="voice-card voice-card-live">
    <BackstageAvatar size={44} />
    <div className="voice-card-copy"><div className="voice-card-title">{label}<span className="live-indicator" /></div><p>{isMicrophoneEnabled ? "Take your time. I’m right here." : "Your microphone is muted."}</p></div>
    <button className="voice-control" onClick={toggleMicrophone} aria-label={isMicrophoneEnabled ? "Mute" : "Unmute"}>{isMicrophoneEnabled ? <Mic size={17} /> : <MicOff size={17} />}</button>
    <button className="mic-button mic-active" onClick={onEnd} aria-label="End voice conversation"><PhoneOff size={17} /></button>
  </div>;
}

/**
 * What has been said and typed in the current call, until the saved messages replace it, with a
 * line for each partner a tool changed, and what Backstage is doing while it thinks. `keep` holds
 * the latest lines, so they can stay on screen after the call ends. `onCard` gets each card as it
 * arrives; `onOpenCard` opens one from its line.
 */
export function LiveTranscript({ typed, keep, onCard, onOpenCard }: { typed: TypedLine[]; keep: RefObject<CallLine[]>; onCard: (card: AgentCard) => void; onOpenCard: (card: AgentCard) => void }) {
  const [cards, setCards] = useState<CallLine[]>([]);
  useDataChannel("backstage.card", (message) => {
    const card: AgentCard = JSON.parse(new TextDecoder().decode(message.payload));
    // Where it arrived: after every line on screen, whatever the two clocks say.
    const at = Math.max(Date.now(), (keep.current.at(-1)?.at ?? 0) + 1);
    setCards((items) => [...items, { role: "assistant", text: "", at, card }]);
    onCard(card);
  });
  const said: CallLine[] = [
    ...useTranscriptions().map((item) => ({ role: item.participantInfo.identity.startsWith("user-") ? "user" as const : "assistant" as const, text: item.text, at: item.streamInfo.timestamp })),
    ...typed.map((item) => ({ role: "user" as const, text: item.text, at: item.at })),
    ...cards,
  ];
  const lines = said.filter((line) => line.card || line.text.trim()).sort((a, b) => a.at - b.at);
  useEffect(() => {
    keep.current = lines;
  });
  const { state } = useVoiceAssistant();
  const [tool, setTool] = useState("");
  useDataChannel("tool", (message) => setTool(new TextDecoder().decode(message.payload)));
  const status = state === "thinking" ? toolStatus[tool] ?? "Thinking…" : null;
  return <>{lines.map((line, index) => <article key={index} className={`message message-${line.role}`}>
    {line.card ? <><div className="message-avatar"><BackstageAvatar size={30} /></div><div className="message-body"><CardLine card={line.card} onOpen={onOpenCard} /></div></>
      : line.role === "assistant" ? <><div className="message-avatar"><BackstageAvatar size={30} /></div><div className="message-body"><div className="message-author">Backstage <time>· {messageTime(new Date(line.at).toISOString())}</time></div><p className="message-text" dir="auto">{line.text}</p></div></> : <div className="user-message"><div className="user-bubble" dir="auto">{line.text}</div><time className="message-time">{messageTime(new Date(line.at).toISOString())}</time></div>}
  </article>)}
    {status && <article className="message message-assistant status-message"><div className="message-avatar"><BackstageAvatar size={30} /></div><div className="message-body"><div className="message-author">Backstage</div><p className="status-line" role="status">{status}</p></div></article>}
  </>;
}

export function CallUpdates({ onChange }: { onChange: () => void }) {
  useDataChannel("backstage.refresh", onChange);
  return null;
}
