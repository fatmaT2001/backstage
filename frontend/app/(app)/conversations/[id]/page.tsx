"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api, ApiError, describeError, type List, type Message } from "@/lib/api";
import { sendMessage } from "@/lib/general-stream";
import { Topbar, useShell, type FirstTurn } from "../../../app-shell";
import { BackstageAvatar } from "../../../backstage-avatar";
import { GeneralComposer } from "../../../general-composer";
import type { VoiceConnection } from "../../../general-call";
import { Skeleton } from "../../../skeleton";
import { Transcript } from "../../../transcript";
import { useToast } from "../../../toast";

const actions: Record<string,string> = {
  search_web: "Looking this up…", manage_agents: "Updating your agents…",
  update_memory: "Updating memory…", list_agents: "Checking your agents…",
  get_training_sessions: "Checking your practice history…",
};

export default function GeneralConversation() {
  const { id } = useParams<{ id: string }>();
  return <Thread key={id} id={id} />;
}

function Thread({ id }: {id:string}) {
  const { conversations, takeFirstTurn, refreshHistory } = useShell();
  const notify = useToast();
  const [messages, setMessages] = useState<Message[] | null>(null);
  const [failed, setFailed] = useState<"missing" | "error" | null>(null);
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState("");
  const [connection, setConnection] = useState<VoiceConnection>();
  const current = useRef<AbortController | null>(null);
  const calling = useRef(false);
  const loadVersion = useRef(0);
  const scroll = useRef<HTMLDivElement>(null);

  async function load(initial = false) {
    const version = ++loadVersion.current;
    if (initial) setFailed(null);
    try {
      const list = await api<List<Message>>(`/api/conversations/${id}/messages`);
      if (version !== loadVersion.current) return;
      setMessages(list.items);
      const first = initial && takeFirstTurn(id);
      if (first) void submit(first);
    } catch (error) {
      if (version !== loadVersion.current) return;
      if (initial) setFailed(error instanceof ApiError && error.status === 404 ? "missing" : "error");
      else notify(describeError(error,"Couldn’t refresh this conversation."));
    }
  }

  useEffect(() => {
    void load(true);
    return () => {
      ++loadVersion.current;
      current.current?.abort();
      calling.current = false;
    };
  }, [id]);

  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [messages, status]);

  function refresh() {
    void load();
    refreshHistory();
  }

  function end(reason?:string) {
    if (!calling.current) return;
    calling.current = false;
    setConnection(undefined);
    if (reason) notify(reason);
    refresh();
  }

  async function submit(turn: FirstTurn) {
    if (current.current || calling.current) return;
    const controller = new AbortController();
    const signal = controller.signal;
    current.current = controller;
    try {
      if (turn.kind === "voice") {
        if (!navigator.mediaDevices?.getUserMedia) {
          notify("Microphone access requires HTTPS or localhost.");
          return;
        }
        setStatus("Connecting…");
        const room = await api<VoiceConnection>(`/api/conversations/${id}/voice`, { method:"POST", signal });
        if (!signal.aborted) {
          calling.current = true;
          setConnection(room);
        }
        return;
      }
      setDraft("");
      setStatus("Thinking…");
      const user:Message = {id:"pending",content:turn.content,role:"user",modality:"text",conversation_id:id,created_at:new Date().toISOString()};
      setMessages(previous => [...(previous ?? []), user]);
      let text = "";
      await sendMessage(id, turn.content, signal, event => {
        if (signal.aborted) return;
        if (event.type === "tool_start") setStatus(actions[event.name] || "Working…");
        if (event.type === "tool_end") setStatus("Thinking…");
        if (event.type === "error") notify(event.message || "Couldn’t reply. Try again.");
        if (event.type === "text") {
          text += event.text;
          setStatus("");
          const reply:Message = {...user, id:"streaming", role:"assistant", content:text};
          setMessages(previous => [...(previous ?? []).filter(m=>m.id !== reply.id), reply]);
        }
      });
    } catch (error) {
      if (signal.aborted) return;
      notify(describeError(error,turn.kind === "voice" ? "Couldn’t start the call." : "The reply was interrupted."));
      if (turn.kind === "text") setDraft(previous=>previous || turn.content);
    } finally {
      if (!signal.aborted) {
        setStatus("");
        if (turn.kind === "text") {
          refreshHistory();
          await load();
        }
        current.current = null;
      }
    }
  }

  const conversation = conversations?.find((item) => item.id === id) ?? null;
  return <>
    <Topbar>{conversation ? <span dir="auto">{conversation.title}</span> : conversations === null ? <Skeleton className="skeleton-title" /> : "Conversation"}</Topbar>
    <div className="conversation-view has-messages" ref={scroll}>
      <div className="messages-wrap">
        {failed === "missing" ? <p className="load-error" role="alert">This conversation isn’t here anymore. <Link href="/">Back to General</Link></p>
          : failed === "error" ? <p className="load-error" role="alert">Couldn’t open this conversation. <button onClick={()=>load(true)}>Try again</button></p>
          : messages === null ? <div role="status" aria-label="Loading conversation"><Skeleton className="skeleton-user" /><Skeleton className="skeleton-assistant" /><Skeleton className="skeleton-user" /></div>
          : messages.length === 0 && !connection && !status ? <p className="empty-note">No messages yet.</p>
          : <Transcript messages={messages} speaker="Backstage" avatar={<BackstageAvatar size={30} />} />}
        {status && <p role="status" className="composer-hint">{status}</p>}
      </div>
    </div>
    <GeneralComposer draft={draft} onDraftChange={setDraft} submit={submit}
      disabled={!messages || !!status || !!current.current}
      call={connection && {connection,refresh,end}} />
  </>;
}
