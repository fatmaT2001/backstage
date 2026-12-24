import type { ReactNode } from "react";
import type { Message } from "@/lib/api";
import { messageTime } from "@/lib/time";
import { PartnerCard } from "./partner-card";

/** Messages oldest first. `speaker` and `avatar` are whoever talks with the user. `status` shows under the reply being written. `onCreate` saves the plan of the latest reply. */
export function Transcript({ messages, speaker, avatar, status, onCreate }: { messages: Message[]; speaker: string; avatar: ReactNode; status?: string | null; onCreate?: () => void }) {
  const last = messages[messages.length - 1];
  return <div className="transcript">{messages.map((message) => <article key={message.key ?? message.id} className={`message message-${message.role}`}>
    {message.role === "user"
      ? <div className="user-message"><div className="user-bubble" dir="auto">{message.content}</div><time className="message-time" dateTime={message.created_at}>{messageTime(message.created_at)}</time></div>
      : <><div className="message-avatar">{avatar}</div><div className="message-body"><div className="message-author">{speaker} <time dateTime={message.created_at}>· {messageTime(message.created_at)}</time></div><p className="message-text" dir="auto">{message.content}</p>{message.card && <PartnerCard card={message.card} onCreate={message === last ? onCreate : undefined} />}{message.id === "reply" && status && <p className="status-line" role="status">{status}</p>}</div></>}
  </article>)}</div>;
}
