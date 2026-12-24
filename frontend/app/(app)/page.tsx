"use client";

import { useState } from "react";
import { Topbar, useShell } from "../app-shell";
import { BackstageAvatar } from "../backstage-avatar";
import { GeneralComposer } from "../general-composer";
import { Skeleton } from "../skeleton";

export default function General() {
  const { profile, loadFailed, startConversation } = useShell();
  const [draft, setDraft] = useState("");
  const firstName = profile?.name?.trim().split(/\s+/)[0] || "there";
  return <>
    <Topbar>General</Topbar>
    <div className="conversation-view">
      <div className="welcome">
        <div className="welcome-avatar"><BackstageAvatar size={140} /></div>
        <div className="eyebrow"><span className="eyebrow-line" /> PRACTICE WITH BACKSTAGE <span className="eyebrow-line" /></div>
        {profile === null && !loadFailed ? <Skeleton className="skeleton-welcome" /> : <h1>Hi <bdi>{firstName}</bdi>, who would you<br />like to <em>practice with?</em></h1>}
        <p>Tell me about a conversation that’s coming up,<br />and I’ll create a partner for you to rehearse it with.</p>
        <div className="suggestion-row">
          <button onClick={() => setDraft("Help me prepare for a job interview")}>Job interview <span>↗</span></button>
          <button onClick={() => setDraft("I want to practice asking for a raise")}>Salary talk <span>↗</span></button>
          <button onClick={() => setDraft("I need to have a hard conversation with ")}>Hard conversation <span>↗</span></button>
        </div>
      </div>
    </div>
    <GeneralComposer draft={draft} onDraftChange={setDraft} submit={startConversation} />
  </>;
}
