"use client";

import { useEffect, useState } from "react";
import { LiveKitRoom, RoomAudioRenderer, StartAudio, useDataChannel, useLocalParticipant, useRoomContext, useVoiceAssistant } from "@livekit/components-react";
import { RoomEvent } from "livekit-client";
import { Mic, MicOff, PhoneOff } from "lucide-react";
import { BackstageAvatar } from "./backstage-avatar";

export type VoiceConnection = { url: string; token: string };
type Controls = { refresh: () => void; end: (reason?: string) => void };

const micError = "Can’t use your microphone. Check browser permissions and try again.";

function Controls({ refresh, end }: Controls) {
  const room = useRoomContext();
  const { localParticipant, isMicrophoneEnabled } = useLocalParticipant();
  const { state } = useVoiceAssistant();
  const [changing, setChanging] = useState(false);
  useDataChannel("backstage.refresh", refresh);
  useEffect(() => {
    const left = () => end();
    room.on(RoomEvent.ParticipantDisconnected, left);
    return () => { room.off(RoomEvent.ParticipantDisconnected, left); };
  }, [room, end]);

  async function toggle() {
    setChanging(true);
    try { await localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled); }
    catch { end(micError); }
    finally { setChanging(false); }
  }
  const label = state === "speaking" ? "Speaking" : state === "thinking" ? "Thinking…" : state === "listening" ? "I’m listening" : "Connecting…";
  return <>
    <RoomAudioRenderer />
    <StartAudio className="icon-button enable-playback" label="Enable audio" />
    <div className="voice-card">
      <BackstageAvatar size={44} />
      <div className="voice-card-copy" role="status">
        <div className="voice-card-title">{label}</div>
        <p>{isMicrophoneEnabled ? "Take your time. I’m right here." : "Your microphone is off."}</p>
      </div>
      <button className="icon-button" onClick={toggle} disabled={changing} aria-label={isMicrophoneEnabled ? "Mute" : "Unmute"}>
        {isMicrophoneEnabled ? <Mic size={18} /> : <MicOff size={18} />}
      </button>
      <button className="mic-button" style={{background:"#a44636"}} onClick={() => end()} aria-label="End voice conversation"><PhoneOff size={17}/></button>
    </div>
  </>;
}

export function GeneralCall({ connection, end, refresh }: {connection: VoiceConnection} & Controls) {
  return <LiveKitRoom serverUrl={connection.url} token={connection.token} audio video={false}
      onDisconnected={() => end()}
      onMediaDeviceFailure={() => end(micError)}
      onError={error => end(error.name === "NotAllowedError" ? micError : "Couldn’t connect to voice. Please try again.")}>
    <Controls refresh={refresh} end={end}/>
  </LiveKitRoom>;
}
