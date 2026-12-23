import type { ReactNode } from "react";
import type { Message } from "@/lib/api";
import { messageTime } from "@/lib/time";

/** Messages oldest first. `speaker` and `avatar` are whoever talks with the user. */
export function Transcript({ messages, speaker, avatar }: { messages: Message[]; speaker: string; avatar: ReactNode }) {
  return <div className="transcript">{messages.map((message) => <article key={message.id} className={`message message-${message.role}`}>
    {message.role === "user"
      ? <div className="user-message"><div className="user-bubble" dir="auto">{message.content}</div><time className="message-time" dateTime={message.created_at}>{messageTime(message.created_at)}</time></div>
      : <><div className="message-avatar">{avatar}</div><div className="message-body"><div className="message-author">{speaker} <time dateTime={message.created_at}>· {messageTime(message.created_at)}</time></div><p className="message-text" dir="auto">{message.content}</p></div></>}
  </article>)}</div>;
}
