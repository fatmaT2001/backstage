"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api, ApiError, type List, type Message } from "@/lib/api";
import { Topbar, useShell } from "../../../app-shell";
import { BackstageAvatar } from "../../../backstage-avatar";
import { GeneralComposer } from "../../../general-composer";
import { Skeleton } from "../../../skeleton";
import { Transcript } from "../../../transcript";

export default function GeneralConversation() {
  const { id } = useParams<{ id: string }>();
  const { conversations } = useShell();
  // null while loading.
  const [messages, setMessages] = useState<Message[] | null>(null);
  const [failed, setFailed] = useState<"missing" | "error" | null>(null);
  const [draft, setDraft] = useState("");
  // The conversation on screen, so a slow answer for one opened earlier is ignored.
  const shownRef = useRef(id);

  async function load() {
    shownRef.current = id;
    setFailed(null);
    setMessages(null);
    try {
      const list = await api<List<Message>>(`/api/conversations/${id}/messages`);
      if (shownRef.current === id) setMessages(list.items);
    } catch (error) {
      if (shownRef.current === id) setFailed(error instanceof ApiError && error.status === 404 ? "missing" : "error");
    }
  }

  useEffect(() => {
    setDraft("");
    load();
  }, [id]);

  const conversation = conversations?.find((item) => item.id === id) ?? null;

  return <>
    <Topbar>{conversation ? <span dir="auto">{conversation.title}</span> : conversations === null ? <Skeleton className="skeleton-title" /> : "Conversation"}</Topbar>
    <div className="conversation-view has-messages">
      <div className="messages-wrap">
        {failed === "missing" ? <p className="load-error" role="alert">This conversation isn’t here anymore. <Link href="/">Back to General</Link></p>
          : failed === "error" ? <p className="load-error" role="alert">Couldn’t open this conversation. <button onClick={load}>Try again</button></p>
          : messages === null ? <div role="status" aria-label="Loading conversation"><Skeleton className="skeleton-user" /><Skeleton className="skeleton-assistant" /><Skeleton className="skeleton-user" /></div>
          : messages.length === 0 ? <p className="empty-note">No messages yet.</p>
          : <Transcript messages={messages} speaker="Backstage" avatar={<BackstageAvatar size={30} />} />}
      </div>
    </div>
    <GeneralComposer draft={draft} onDraftChange={setDraft} />
  </>;
}
