"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { LiveKitRoom, RoomAudioRenderer, useLocalParticipant, useTrackVolume, useVoiceAssistant } from "@livekit/components-react";
import { Room } from "livekit-client";
import { Mic, MicOff, PhoneOff } from "lucide-react";
import type { Agent, TrainingSession } from "@/lib/api";
import { clock } from "@/lib/time";
import { AgentAvatar } from "./agent-avatar";
import { Dialog } from "./dialog";
import { micError, type VoiceConnection } from "./general-call";
import { useToast } from "./toast";

const LIMIT_SECONDS = 10 * 60;
const WRAP_UP_SECONDS = LIMIT_SECONDS - 60;

/**
 * The full-screen call for a session. With `voice` it joins the session's room, where the
 * Role-playing Agent plays the partner; without it, in preview mode, no microphone connects.
 * `onEnd` runs once, however the call ends: the user hangs up, the partner ends the scene, or
 * time runs out.
 */
export function PracticeCall({ agent, session, voice, ending, onEnd }: { agent: Agent; session: TrainingSession; voice: VoiceConnection | null; ending: boolean; onEnd: () => void }) {
  const [room] = useState(() => new Room());
  const [elapsed, setElapsed] = useState(0);
  const [left, setLeft] = useState(false);
  const ended = useRef(false);
  const notify = useToast();
  const startedAt = new Date(session.started_at).getTime();

  function finish() {
    if (ended.current) return;
    ended.current = true;
    setLeft(true);
    onEnd();
  }

  function hangUp() {
    if (voice && room.state !== "disconnected") room.disconnect();
    else finish();
  }

  useEffect(() => {
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - startedAt) / 1000)), 500);
    return () => clearInterval(timer);
  }, [startedAt]);

  useEffect(() => {
    if (elapsed >= LIMIT_SECONDS && !ending) hangUp();
  }, [elapsed, ending]);

  return <Dialog label={`Practice session with ${agent.name}`} className="call" onClose={hangUp}>
    <LiveKitRoom room={room} serverUrl={voice?.url} token={voice?.token} connect={voice !== null && !left} audio
      onDisconnected={finish}
      onError={(error) => { if (ended.current) return; notify(error.name === "NotAllowedError" ? micError : "Couldn’t connect to the call. Please try again."); hangUp(); }}
      style={{ display: "contents" }}>
      <div className="call-stage">
        <div className="call-top">
          <div className="call-pill call-who"><b dir="auto">{agent.name}</b><span dir="auto">{agent.role}</span></div>
          <p className="call-pill call-timer"><span>{clock(Math.min(elapsed, LIMIT_SECONDS))}</span> / {clock(LIMIT_SECONDS)}</p>
        </div>
        <div className="call-center">
          {voice ? <SpeakingPortrait agent={agent} /> : <div className="call-portrait"><AgentAvatar name={agent.name} avatar={agent.avatar} size={200} /></div>}
          {voice ? <CallState name={agent.name} /> : <p className="call-status">Preview · microphone off</p>}
          <p className="call-breath">Take a breath. It’s just practice.</p>
          <p className="call-wrap-up" role="status">{elapsed >= WRAP_UP_SECONDS ? "One minute left." : ""}</p>
        </div>
        <div className="call-controls">
          {voice && <MuteButton />}
          <button type="button" className="button-primary call-end" onClick={hangUp} aria-busy={ending}><PhoneOff size={19} /> End session</button>
        </div>
      </div>
      <RoomAudioRenderer />
    </LiveKitRoom>
  </Dialog>;
}

/** The partner's portrait, whose rings swell with the partner's voice. */
function SpeakingPortrait({ agent }: { agent: Agent }) {
  const { audioTrack } = useVoiceAssistant();
  const volume = useTrackVolume(audioTrack);
  return <div className="call-portrait" style={{ "--voice": volume } as CSSProperties}><AgentAvatar name={agent.name} avatar={agent.avatar} size={200} /></div>;
}

function CallState({ name }: { name: string }) {
  const { state } = useVoiceAssistant();
  const label = state === "speaking" ? `${name} is speaking` : state === "thinking" ? `${name} is thinking` : state === "listening" ? "Your turn" : "Connecting…";
  return <p className="call-status" role="status"><span className="live-indicator" />{label}</p>;
}

function MuteButton() {
  const { localParticipant, isMicrophoneEnabled } = useLocalParticipant();
  const notify = useToast();

  async function toggleMicrophone() {
    try {
      await localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled);
    } catch {
      notify(micError);
    }
  }

  return <button type="button" className="voice-control call-mute" onClick={toggleMicrophone} aria-label={isMicrophoneEnabled ? "Mute" : "Unmute"}>{isMicrophoneEnabled ? <Mic size={22} /> : <MicOff size={22} />}</button>;
}
