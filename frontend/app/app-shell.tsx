"use client";

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronLeft, MessageCircle, PanelLeftClose, PanelLeftOpen, Plus, Trash2, Users, X } from "lucide-react";
import { api, describeError, type Conversation, type List, type Profile } from "@/lib/api";
import { demoMode } from "@/lib/demo";
import { createClient } from "@/lib/supabase/client";
import { currentTheme, saveTheme } from "@/lib/theme";
import { signOut } from "./auth/actions";
import { BackstageAvatar } from "./backstage-avatar";
import { ConfirmDialog, Dialog } from "./dialog";
import { Skeleton } from "./skeleton";
import { SubmitButton } from "./submit-button";
import { ThemeToggle } from "./theme-toggle";
import { useToast } from "./toast";

// profile and conversations are null while they load.
export type FirstTurn = { kind: "text"; content: string } | { kind: "voice" };
type Shell = {
  profile: Profile | null; conversations: Conversation[] | null; loadFailed: boolean;
  pageSlot: HTMLElement | null;
  startConversation: (turn?: FirstTurn) => Promise<void>;
  takeFirstTurn: (id: string) => FirstTurn | undefined;
  refreshHistory: () => void;
  upsertConversation: (conversation: Conversation) => void;
};

const HISTORY_KEY = "backstage-history";

const ShellContext = createContext<Shell | null>(null);

/** What the shell loaded, for the page inside it. */
export function useShell() {
  return useContext(ShellContext)!;
}

/** The page's part of the top bar: its title or breadcrumb, and on phones a back button to `back`. */
export function PageTitle({ children, back }: { children?: ReactNode; back?: string }) {
  const { pageSlot } = useShell();
  if (!pageSlot) return null;
  return createPortal(<>
    {back && <Link className="icon-button page-back" href={back} aria-label="Back"><ChevronLeft size={20} /></Link>}
    {children && <div className="page-title">{children}</div>}
  </>, pageSlot);
}

/** What every signed-in page shares: the top bar with General, My Agents and the account, and on General pages the conversations. */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const notify = useToast();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [conversations, setConversations] = useState<Conversation[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [picture, setPicture] = useState<string | null>(null);
  const [pictureFailed, setPictureFailed] = useState(false);
  // The conversations panel: a drawer on phones, hideable on wider screens.
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyHidden, setHistoryHidden] = useState(false);
  const [pageSlot, setPageSlot] = useState<HTMLDivElement | null>(null);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [confirmClearMemory, setConfirmClearMemory] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const accountMenuRef = useRef<HTMLDivElement>(null);
  // Hold the first turn in memory across the route change, never in the URL.
  const pending = useRef<{ id: string; turn: FirstTurn } | null>(null);
  const refreshVersion = useRef(0);

  async function load(quiet = false) {
    const version = ++refreshVersion.current;
    if (!quiet) {
      setLoadFailed(false);
      setConversations(null);
    }
    try {
      const [me, list] = await Promise.all([api<Profile>("/api/me"), api<List<Conversation>>("/api/conversations")]);
      if (version !== refreshVersion.current) return;
      setLoadFailed(false);
      setProfile(me);
      setConversations(list.items);
    } catch (error) {
      if (version !== refreshVersion.current) return;
      if (!quiet) setLoadFailed(true);
      notify(describeError(error, "Couldn’t load your conversations."));
    }
  }

  useEffect(() => {
    load();
    setHistoryHidden(localStorage.getItem(HISTORY_KEY) === "hidden");
    // Google's profile picture comes with the sign-in, not from the API.
    if (!demoMode) createClient().auth.getSession().then(({ data }) => {
      const metadata = data.session?.user.user_metadata ?? {};
      setPicture(metadata.avatar_url || metadata.picture || null);
    });
  }, []);

  useEffect(() => {
    setHistoryOpen(false);
    setAccountMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!accountMenuOpen) return;
    function closeOnClickOutside(event: MouseEvent) {
      if (!accountMenuRef.current?.contains(event.target as Node)) setAccountMenuOpen(false);
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setAccountMenuOpen(false);
    }
    document.addEventListener("mousedown", closeOnClickOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnClickOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [accountMenuOpen]);

  function takeFirstTurn(id: string) {
    if (pending.current?.id !== id) return;
    const { turn } = pending.current;
    pending.current = null;
    return turn;
  }

  async function startConversation(turn?: FirstTurn) {
    setBusy("new");
    try {
      const conversation = await api<Conversation>("/api/conversations", { method: "POST", body: JSON.stringify({}) });
      if (window.location.pathname !== pathname) return;
      pending.current = turn ? { id: conversation.id, turn } : null;
      setConversations((items) => [conversation, ...(items ?? [])]);
      router.push(`/conversations/${conversation.id}`);
    } catch (error) {
      notify(describeError(error, "Couldn’t start a conversation."));
    } finally {
      setBusy(null);
    }
  }

  function upsertConversation(conversation: Conversation) {
    setConversations((items) => [conversation, ...(items ?? []).filter((item) => item.id !== conversation.id)]);
  }

  async function deleteConversation(id: string) {
    setBusy(`delete:${id}`);
    try {
      await api(`/api/conversations/${id}`, { method: "DELETE" });
      setConversations((items) => (items ?? []).filter((item) => item.id !== id));
      setDeletingId(null);
      if (pathname === `/conversations/${id}`) router.push("/");
    } catch (error) {
      notify(describeError(error, "Couldn’t delete the conversation."));
    } finally {
      setBusy(null);
    }
  }

  function hideHistory(hidden: boolean) {
    setHistoryHidden(hidden);
    localStorage.setItem(HISTORY_KEY, hidden ? "hidden" : "shown");
  }

  function switchTheme() {
    saveTheme(currentTheme() === "dark" ? "light" : "dark");
    setAccountMenuOpen(false);
  }

  function openMemory() {
    setAccountMenuOpen(false);
    setMemoryOpen(true);
  }

  async function clearMemory() {
    setBusy("clear-memory");
    try {
      await api("/api/me/memory", { method: "DELETE" });
      setProfile((current) => current && { ...current, long_term_memory: "" });
      setConfirmClearMemory(false);
    } catch (error) {
      notify(describeError(error, "Couldn’t clear the memory."));
    } finally {
      setBusy(null);
    }
  }

  const onGeneral = pathname === "/" || pathname.startsWith("/conversations/");
  const onAgents = pathname.startsWith("/agents") || pathname.startsWith("/sessions/");
  const displayName = profile?.name || profile?.email?.split("@")[0] || "Your account";
  const initial = displayName.slice(0, 1).toLocaleUpperCase();
  const deleting = conversations?.find((item) => item.id === deletingId) ?? null;

  return <ShellContext.Provider value={{ profile, conversations, loadFailed, pageSlot, startConversation, takeFirstTurn, refreshHistory: () => load(true), upsertConversation }}>
    <div className="app-shell">
      <header className="topnav">
        {onGeneral && <button className="icon-button mobile-menu" onClick={() => setHistoryOpen(true)} aria-label="Show conversations"><PanelLeftOpen size={19} /></button>}
        {onGeneral && historyHidden && <button className="icon-button history-expand" onClick={() => hideHistory(false)} aria-label="Show conversations" title="Show conversations"><PanelLeftOpen size={18} /></button>}
        <Link className="brand" href="/"><BackstageAvatar size={30} /><span className="brand-name">backstage<span className="brand-period">.</span></span></Link>
        {demoMode && <span className="preview-badge">Preview</span>}
        <nav className="topnav-tabs" aria-label="Main">
          <Link className="nav-item" href="/" aria-current={onGeneral ? "page" : undefined}><MessageCircle size={17} /> General</Link>
          <Link className="nav-item" href="/agents" aria-current={onAgents ? "page" : undefined}><Users size={17} /> My Agents</Link>
        </nav>
        <div className="topnav-page" ref={setPageSlot} />
        <div className="topnav-end">
          <ThemeToggle />
          <div className="account-menu-wrap" ref={accountMenuRef}>
            <button className="account-menu-trigger" type="button" aria-label="Account options" aria-haspopup="menu" aria-expanded={accountMenuOpen} onClick={() => setAccountMenuOpen((open) => !open)}>
              <span className="profile-avatar">{profile === null ? null : picture && !pictureFailed ? <img src={picture} alt="" onError={() => setPictureFailed(true)} /> : initial}</span>
            </button>
            {accountMenuOpen && <div className="account-menu" role="menu">
              <div className="account-menu-who">{profile === null ? <><Skeleton className="skeleton-name" /><Skeleton className="skeleton-email" /></> : <><b dir="auto">{displayName}</b><small>{profile.email ?? "Account"}</small></>}</div>
              <button type="button" role="menuitem" className="account-menu-theme" onClick={switchTheme}><span className="theme-moon">Dark mode</span><span className="theme-sun">Light mode</span></button>
              <button type="button" role="menuitem" onClick={openMemory} disabled={profile === null}>What Backstage remembers</button>
              <form action={signOut}><SubmitButton role="menuitem">Sign out</SubmitButton></form>
            </div>}
          </div>
        </div>
      </header>

      <div className="app-body">
        {onGeneral && <aside className={`history${historyOpen ? " history-open" : ""}${historyHidden ? " history-hidden" : ""}`} aria-label="Conversations">
          <div className="history-top">
            <button className="history-new" onClick={() => startConversation()} aria-busy={busy === "new"} disabled={conversations === null || busy === "new"}><Plus size={16} /> New conversation</button>
            <button className="icon-button history-hide" onClick={() => hideHistory(true)} aria-label="Hide conversations" title="Hide conversations"><PanelLeftClose size={18} /></button>
            <button className="icon-button mobile-close" onClick={() => setHistoryOpen(false)} aria-label="Close conversations"><X size={18} /></button>
          </div>
          <h2 className="history-label">CONVERSATIONS</h2>
          <div className="conversation-list">
            {loadFailed && <p className="load-error" role="alert">Couldn’t load your conversations. <button onClick={() => load()}>Try again</button></p>}
            {conversations === null && !loadFailed && <div role="status" aria-label="Loading conversations">{[0, 1, 2, 3].map((row) => <Skeleton key={row} className="skeleton-conversation" />)}</div>}
            {conversations?.length === 0 && <p className="history-note">Your conversations with the General Assistant show up here.</p>}
            {conversations?.map((conversation) => <div key={conversation.id} className={`conversation-item ${pathname === `/conversations/${conversation.id}` ? "conversation-active" : ""}`} aria-busy={busy === `delete:${conversation.id}`}>
              <Link className="conversation-title" href={`/conversations/${conversation.id}`} aria-current={pathname === `/conversations/${conversation.id}` ? "page" : undefined} dir="auto">{conversation.title}</Link>
              <button className="conversation-delete" onClick={() => setDeletingId(conversation.id)} aria-label={`Delete ${conversation.title}`} title="Delete"><Trash2 size={14} /></button>
            </div>)}
          </div>
        </aside>}
        <main className="main-panel">{children}</main>
        {historyOpen && <button className="history-scrim" onClick={() => setHistoryOpen(false)} aria-label="Close conversations" />}
      </div>
    </div>

    {memoryOpen && <Dialog label="What Backstage remembers" onClose={() => setMemoryOpen(false)}>
      <div className="dialog-header"><h2 className="dialog-title">What Backstage remembers</h2><button className="icon-button" onClick={() => setMemoryOpen(false)} aria-label="Close"><X size={18} /></button></div>
      {profile?.long_term_memory ? <p className="memory-text" dir="auto">{profile.long_term_memory}</p> : <p className="dialog-body">Nothing yet. The assistant keeps what helps it plan your practice.</p>}
      <div className="dialog-actions"><button className="button-danger" onClick={() => setConfirmClearMemory(true)} disabled={!profile?.long_term_memory}>Clear memory</button></div>
    </Dialog>}
    {confirmClearMemory && <ConfirmDialog title="Clear memory?" body="Backstage will forget everything it remembers about you. Your conversations and agents stay. This can’t be undone." confirmLabel="Clear memory" busy={busy === "clear-memory"} onConfirm={clearMemory} onCancel={() => setConfirmClearMemory(false)} />}
    {deleting && <ConfirmDialog title="Delete this conversation?" body={`“${deleting.title}” and its messages will be permanently deleted.`} confirmLabel="Delete conversation" busy={busy === `delete:${deleting.id}`} onConfirm={() => deleteConversation(deleting.id)} onCancel={() => setDeletingId(null)} />}
  </ShellContext.Provider>;
}
