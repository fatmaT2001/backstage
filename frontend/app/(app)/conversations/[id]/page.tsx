"use client";

import { useEffect, useRef, useState } from "react";
import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { Room } from "livekit-client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, describeError, streamEvents, type AgentCard, type Conversation, type Message, type MessageList } from "@/lib/api";
import { queries, removeAgent } from "@/lib/queries";
import { toolStatus } from "@/lib/tool-status";
import { AgentPanel } from "../../../agent-panel";
import { PageTitle, useShell, type FirstTurn } from "../../../app-shell";
import { BackstageAvatar } from "../../../backstage-avatar";
import { GeneralComposer } from "../../../general-composer";
import { CallUpdates, LiveTranscript, micError, type CallLine, type TypedLine, type VoiceConnection } from "../../../general-call";
import { Skeleton } from "../../../skeleton";
import { Transcript } from "../../../transcript";
import { useToast } from "../../../toast";

const changingTools = new Set(["create_agent", "update_agent", "delete_agent", "update_memory"]);

/** Keeps the newest message in view. A callback ref, because LiveKitRoom mounts its children one render late, after an effect would have looked. */
function followNewest(list: HTMLDivElement | null) {
  if (!list) return;
  const view = list.parentElement!;
  const observer = new ResizeObserver(() => view.scrollTo({ top: view.scrollHeight }));
  observer.observe(list);
  return () => observer.disconnect();
}

/** The conversation's newest partner as it is now: it may have changed or gone since its card. */
function newestPartner({ items, partner }: MessageList): AgentCard | null {
  const newest = items.flatMap((message) => message.cards ?? []).at(-1);
  return newest && partner ? { ...newest, ...partner } : null;
}

export default function GeneralConversation() {
  const { id } = useParams<{ id: string }>();
  return <Thread key={id} id={id} />;
}

function Thread({ id }: { id: string }) {
  const { conversations, takeFirstTurn, refreshAfterAssistant, upsertConversation } = useShell();
  const notify = useToast();
  const queryClient = useQueryClient();
  const [cached] = useState(() => queryClient.getQueryData(queries.messages(id).queryKey));
  // Kept apart from the cache, so a reload can't replace an answer while it is being written.
  const [messages, setMessages] = useState<Message[] | null>(cached?.items ?? null);
  const [failed, setFailed] = useState<"missing" | "error" | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [voice, setVoice] = useState<VoiceConnection | null>(null);
  const [typedInCall, setTypedInCall] = useState<TypedLine[]>([]);
  // The partner in the panel, and whether a phone shows it.
  const [panel, setPanel] = useState<AgentCard | null>(cached ? newestPartner(cached) : null);
  const [panelOpen, setPanelOpen] = useState(false);
  const [room] = useState(() => new Room());
  const opening = useRef(0);
  const callLines = useRef<CallLine[]>([]);

  function loadMessages() {
    return queryClient.query({ ...queries.messages(id), staleTime: 0 });
  }

  async function openConversation() {
    const version = ++opening.current;
    setFailed(null);
    try {
      const loaded = await loadMessages();
      if (version !== opening.current) return;
      setMessages(loaded.items);
      setPanel(newestPartner(loaded));
      const first = takeFirstTurn(id);
      if (first) void submit(first);
    } catch (error) {
      if (version !== opening.current) return;
      if (error instanceof ApiError && error.status === 404) setFailed("missing");
      else if (!cached) setFailed("error");
    }
  }

  useEffect(() => {
    void openConversation();
    return () => {
      ++opening.current;
    };
  }, [id]);

  /** A card a tool just answered with. A deleted partner leaves the panel if it is there. */
  function showCard(card: AgentCard) {
    if (card.status === "deleted") removeAgent(queryClient, card.agent_id);
    setPanel((current) => (card.status !== "deleted" ? card : current?.agent_id === card.agent_id ? null : current));
  }

  /** Opens the partner of a card's line, keeping the panel's newer copy when it shows the same one. */
  function openCard(card: AgentCard) {
    setPanel((current) => (current?.agent_id === card.agent_id ? current : card));
    setPanelOpen(true);
  }

  async function refreshTitle(messageCount: number) {
    const title = conversations?.find((item) => item.id === id)?.title ?? "New conversation";
    if (messageCount < 2 || (messageCount > 8 && title !== "New conversation")) return;
    upsertConversation(await api<Conversation>(`/api/conversations/${id}/title`, { method: "POST" }));
  }

  async function submit(turn: FirstTurn) {
    // A reload still on its way would replace what this turn adds.
    ++opening.current;
    if (turn.kind === "voice") await startCall();
    else await sendMessage(turn.content);
  }

  async function sendMessage(text: string) {
    if (!text || sending) return;
    setDraft("");
    if (voice) {
      try {
        await room.localParticipant.sendText(text, { topic: "lk.chat" });
        setTypedInCall((lines) => [...lines, { text, at: Date.now() }]);
      } catch {
        setDraft(text);
        notify("Couldn’t send your message. Try again.");
      }
      return;
    }
    setSending(true);
    setStatus("Thinking…");
    const pending: Message = { id: "pending", conversation_id: id, role: "user", content: text, modality: "text", created_at: new Date().toISOString(), key: crypto.randomUUID() };
    const replyKey = crypto.randomUUID();
    let typing: ReturnType<typeof setInterval> | undefined;
    setMessages((items) => [...(items ?? []), pending]);
    try {
      let answer = "";
      let shown = 0;
      let streaming = true;
      let typed = () => {};
      const allTyped = new Promise<void>((resolve) => (typed = resolve));
      let waitingOn: string | null = "Thinking…";
      let shownStatus: string | null = "Thinking…";
      const showStatus = (next: string | null) => {
        if (next !== shownStatus) setStatus((shownStatus = next));
      };
      const cards: AgentCard[] = [];
      const showReply = () => {
        const reply: Message = { id: "reply", conversation_id: id, role: "assistant", content: answer.slice(0, shown), modality: "text", created_at: new Date().toISOString(), cards: [...cards], key: replyKey };
        setMessages((items) => [...(items ?? []).filter((item) => item.id !== "reply"), reply]);
      };
      typing = setInterval(() => {
        if (shown < answer.length) {
          shown = Math.min(answer.length, shown + Math.max(2, Math.ceil((answer.length - shown) / 25)));
          showReply();
          showStatus(null);
        } else {
          showStatus(waitingOn);
          if (!streaming) typed();
        }
      }, 30);
      await streamEvents(`/api/conversations/${id}/messages`, { method: "POST", body: JSON.stringify({ content: text }) }, (event) => {
        if (event.type === "text") {
          answer += event.text;
          waitingOn = null;
        } else if (event.type === "tool_start") waitingOn = toolStatus[event.name] ?? "Working on it…";
        else if (event.type === "tool_end") {
          waitingOn = "Thinking…";
          if (event.card) {
            cards.push(event.card);
            showCard(event.card);
            showReply();
          }
          if (event.ok && changingTools.has(event.name)) refreshAfterAssistant();
        }
        else if (event.type === "slow" && waitingOn) waitingOn = "This is taking longer than usual…";
      });
      streaming = false;
      await allTyped;
      void syncSaved();
    } catch (error) {
      setMessages((items) => (items ?? []).filter((item) => item !== pending && item.id !== "reply"));
      setDraft(text);
      notify(describeError(error, "Backstage couldn’t answer just now."));
    } finally {
      clearInterval(typing);
      setSending(false);
      setStatus(null);
    }
  }

  /** Swaps the shown messages for their saved copies in place, then updates the title. */
  async function syncSaved() {
    try {
      const saved = await loadMessages();
      setMessages((items) => saved.items.map((message, index) => ({ ...message, key: items?.[index]?.key ?? message.id })));
      await refreshTitle(saved.items.length);
    } catch (error) {
      console.error("refreshing the conversation failed", error);
    }
  }

  async function startCall() {
    if (!navigator.mediaDevices?.getUserMedia) {
      notify("Microphone access requires HTTPS or localhost.");
      return;
    }
    try {
      setTypedInCall([]);
      setVoice(await api<VoiceConnection>(`/api/conversations/${id}/voice`, { method: "POST" }));
    } catch (error) {
      notify(describeError(error, "Couldn’t start the voice conversation."));
    }
  }

  async function endCall() {
    const spoken = callLines.current;
    callLines.current = [];
    setMessages((items) => [...(items ?? []), ...spoken.map((line, index) => ({ id: `call-${index}`, conversation_id: id, role: line.role, content: line.text, modality: "voice" as const, created_at: new Date(line.at).toISOString(), cards: line.card ? [line.card] : [], key: `call-${line.at}-${index}` }))]);
    setVoice(null);
    refreshAfterAssistant();
    setSyncing(true);
    await new Promise((resolve) => setTimeout(resolve, 1500));
    await syncSaved();
    setSyncing(false);
  }

  const conversation = conversations?.find((item) => item.id === id) ?? null;
  const replying = messages?.some((message) => message.id === "reply") ?? false;
  return <LiveKitRoom room={room} serverUrl={voice?.url} token={voice?.token} connect={voice !== null} audio
    onDisconnected={() => { if (voice) endCall(); }}
    onError={(error) => { if (!voice) return; notify(error.name === "NotAllowedError" ? micError : "Couldn’t connect to voice. Please try again."); endCall(); }}
    style={{ display: "contents" }}>
    <PageTitle>{conversation ? <span dir="auto">{conversation.title}</span> : conversations === null ? <Skeleton className="skeleton-title" /> : "Conversation"}</PageTitle>
    <div className="conversation-split">
      <div className="conversation-column">
        <div className="conversation-view has-messages">
          <div className="messages-wrap" ref={followNewest}>
            {failed === "missing" ? <p className="load-error" role="alert">This conversation isn’t here anymore. <Link href="/">Back to General</Link></p>
              : failed === "error" ? <p className="load-error" role="alert">Couldn’t open this conversation. <button onClick={openConversation}>Try again</button></p>
              : messages === null ? <div role="status" aria-label="Loading conversation"><Skeleton className="skeleton-user" /><Skeleton className="skeleton-assistant" /><Skeleton className="skeleton-user" /></div>
              : <>
                {messages.length === 0 && !voice && !status && <p className="empty-note">No messages yet.</p>}
                <Transcript messages={messages} status={status} speaker="Backstage" avatar={<BackstageAvatar size={30} />} onOpenCard={openCard} />
                {voice && <LiveTranscript typed={typedInCall} keep={callLines} onCard={showCard} onOpenCard={openCard} />}
                {status && !replying && <article className="message message-assistant status-message"><div className="message-avatar"><BackstageAvatar size={30} /></div><div className="message-body"><div className="message-author">Backstage</div><p className="status-line" role="status">{status}</p></div></article>}
              </>}
          </div>
        </div>
        <GeneralComposer draft={draft} onDraftChange={setDraft} submit={submit}
          disabled={!messages || sending || syncing}
          onEndCall={voice ? () => room.disconnect() : undefined} />
      </div>
      {panel && <AgentPanel card={panel} open={panelOpen} onClose={() => setPanelOpen(false)} onDeleted={() => { setPanel(null); setPanelOpen(false); }} />}
    </div>
    <RoomAudioRenderer />
    {voice && <CallUpdates onChange={refreshAfterAssistant} />}
  </LiveKitRoom>;
}
