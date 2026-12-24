import type { ReactNode } from "react";
import type { AgentCard, Message } from "@/lib/api";
import { messageTime } from "@/lib/time";
import { CardLine } from "./agent-panel";

/** Messages oldest first. `speaker` and `avatar` are whoever talks with the user. A reply shows a line for each partner its tools changed, which `onOpenCard` opens. `status` shows under the reply being written. */
export function Transcript({ messages, speaker, avatar, status, onOpenCard }: { messages: Message[]; speaker: string; avatar: ReactNode; status?: string | null; onOpenCard?: (card: AgentCard) => void }) {
  return <div className="transcript">{messages.map((message) => <article key={message.key ?? message.id} className={`message message-${message.role}`}>
    {message.role === "user"
      ? <div className="user-message"><div className="user-bubble" dir="auto">{message.content}</div><time className="message-time" dateTime={message.created_at}>{messageTime(message.created_at)}</time></div>
      : <><div className="message-avatar">{avatar}</div><div className="message-body">
        <div className="message-author">{speaker} <time dateTime={message.created_at}>· {messageTime(message.created_at)}</time></div>
        {onOpenCard && message.cards?.map((card, index) => <div key={index}><CardLine card={card} onOpen={onOpenCard} /></div>)}
        {message.content && <p className="message-text" dir="auto">{message.content}</p>}
        {message.id === "reply" && status && <p className="status-line" role="status">{status}</p>}
      </div></>}
  </article>)}</div>;
}
