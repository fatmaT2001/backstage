import { apiResponse } from "./api";

export type StreamEvent = {type:"tool_start" | "tool_end"; name:string} | {type:"text"; text:string} | {type:"error"; message:string} | {type:"done"};

/** Handle UTF-8 and event boundaries split across arbitrary HTTP chunks. */
export async function sendMessage(id:string, content:string, signal:AbortSignal, onEvent:(event:StreamEvent)=>void) {
  const response = await apiResponse(`/api/conversations/${id}/messages`, {
    method: "POST", headers:{Accept:"text/event-stream"}, body:JSON.stringify({content}), signal,
  });
  if (!response.body) throw new Error("No message stream");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const chunk = await reader.read();
      buffer += chunk.value ?? "";
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = chunk.done ? "" : frames.pop()!;
      for (const frame of frames) {
        const data = frame.split(/\r?\n/).filter(line=>line.startsWith("data:")).map(line=>line.slice(5).trimStart()).join("\n");
        if(!data) continue;
        const event = JSON.parse(data) as StreamEvent;
        onEvent(event);
        if(event.type==="done" || event.type==="error") return;
      }
      if(chunk.done) throw new Error("Stream interrupted");
    }
  } finally {
    await reader.cancel().catch(()=>{});
  }
}
