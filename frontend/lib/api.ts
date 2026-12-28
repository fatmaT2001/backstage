import { createClient } from "@/lib/supabase/client";
import { demoFetch, demoMode } from "@/lib/demo";

// The shapes the API returns; see /api/docs.
export type Profile = { id: string; name: string | null; email: string | null; long_term_memory: string; created_at: string; updated_at: string };
// What /api/me returns: every page shows both.
export type Me = Profile & { conversations: Conversation[] };
export type Conversation = { id: string; type: "general" | "role_playing"; title: string; created_at: string; updated_at: string };
export type Avatar = "mona" | "layla" | "nour" | "huda" | "tarek" | "yousef" | "omar" | "adam";
// A partner a tool created, updated or deleted, as its answer carried it.
export type AgentCard = { status: "created" | "updated" | "deleted"; agent_id: string; name: string; role: string; persona: string; scenario: string; difficulty: "easy" | "medium" | "hard"; avatar: Avatar | null; language: string; training_objectives: { title: string }[] };
export type Message = { id: string; conversation_id: string; role: "user" | "assistant"; content: string; modality: "voice" | "text"; created_at: string; cards?: AgentCard[]; key?: string };
export type Agent = { id: string; name: string; role: string; persona: string; scenario: string; difficulty: "easy" | "medium" | "hard"; avatar: Avatar | null; training_objectives: { title: string }[]; language: string; created_at: string; updated_at: string };
// An agent as the list shows it.
export type AgentSummary = Pick<Agent, "id" | "name" | "role" | "scenario" | "difficulty" | "avatar"> & { session_count: number; best_score: number | null };
// A null score means the session gave no chance to show that objective. you_said and try_instead come as a pair.
export type Assessment = { title: string; score: number | null; what_worked: string | null; what_to_improve: string | null; you_said: string | null; try_instead: string | null };
export type Report = { summary: string; training_objectives: Assessment[]; recommendations: string[]; overall_score: number | null };
// A session as its agent's page lists it.
export type SessionSummary = { id: string; title: string; status: "active" | "completed" | "abandoned"; started_at: string; ended_at: string | null; duration_seconds: number | null; has_report: boolean; overall_score: number | null };
export type TrainingSession = SessionSummary & { agent_id: string; conversation_id: string; report: Report | null };
export type AgentDetails = Agent & { sessions: SessionSummary[] };
export type SessionDetails = TrainingSession & { agent: Pick<Agent, "id" | "name" | "avatar">; messages: Message[] };
export type List<T> = { items: T[] };
// `partner` is the agent the newest card is about, as it is now.
export type MessageList = List<Message> & { partner: Agent | null };

// The same codes as `ErrorCode` in backend/src/backstage/errors.py.
export type ErrorCode = "UNAUTHORIZED" | "NOT_FOUND" | "BAD_REQUEST" | "VALIDATION_ERROR" | "SESSION_LIMIT_REACHED" | "AGENT_NOT_READY" | "CONVERSATION_EMPTY" | "INTERNAL_ERROR";

/** A failed request: the HTTP status, and the server's own code and message when it sent them. */
export class ApiError extends Error {
  constructor(readonly status: number, readonly code: ErrorCode | null, message: string) {
    super(message);
  }
}

/** What to tell the user about a failure. `action` says what failed, for errors with no better reason. */
export function describeError(error: unknown, action: string): string {
  if (error instanceof ApiError && error.status === 401) return "Your session has ended. Please sign in again.";
  if (error instanceof ApiError && error.status === 429) return "Backstage is getting too many requests right now. Please try again in a minute.";
  // The server's own messages for its expected refusals are written for people.
  if (error instanceof ApiError && error.status < 500 && error.message) return error.message;
  // fetch rejects with a TypeError when the network is down or the server can't be reached.
  if (error instanceof TypeError) return "Can’t reach Backstage. Check your connection and try again.";
  return `${action} Please try again.`;
}

export async function apiResponse(path: string, init: RequestInit = {}): Promise<Response> {
  if (demoMode) return check(await demoFetch(path, init), init);
  const supabase = createClient();
  const { data } = await supabase.auth.getSession();
  const request = {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${data.session?.access_token ?? ""}`,
      ...init.headers,
    },
  };
  // All paths already include /api. Accept a bare origin and Vercel's /api alike.
  const base = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "").replace(/\/api$/, "");
  const response = await fetch(base + path, request);
  if (response.status === 401) {
    await supabase.auth.signOut({ scope: "local" });
    window.location.assign("/auth?error=Your%20session%20has%20ended.%20Please%20sign%20in%20again.");
  }
  return check(response, init);
}

async function check(response: Response, init: RequestInit) {
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    console.error(`${init.method ?? "GET"} failed: ${response.status}`);
    throw new ApiError(response.status, body.error?.code ?? null, body.error?.message ?? "");
  }
  return response;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiResponse(path, init);
  return response.status === 204 ? (undefined as T) : response.json();
}

export type Failure = "rate_limited" | "failed";

export type StreamEvent =
  | { type: "text"; text: string }
  | { type: "tool_start"; name: string }
  | { type: "tool_end"; name: string; ok: boolean; card: AgentCard | null }
  | { type: "heartbeat" }
  | { type: "slow" }
  | { type: "error"; reason: Failure }
  | { type: "done" };

const SLOW_AFTER_MS = 10_000;
const STALLED_AFTER_MS = 30_000;

/**
 * Hands over the server's events, one JSON object per line, as they arrive. Adds a `slow` event
 * after SLOW_AFTER_MS without progress. Fails on an `error` event, on STALLED_AFTER_MS without
 * any event, heartbeats included, and on a stream that ends without `done`.
 */
export async function streamEvents(path: string, init: RequestInit, onEvent: (event: StreamEvent) => void) {
  const controller = new AbortController();
  let slow: ReturnType<typeof setTimeout> | undefined;
  let stalled: ReturnType<typeof setTimeout> | undefined;
  function heard(progress: boolean) {
    clearTimeout(stalled);
    stalled = setTimeout(() => controller.abort(), STALLED_AFTER_MS);
    if (!progress) return;
    clearTimeout(slow);
    slow = setTimeout(() => onEvent({ type: "slow" }), SLOW_AFTER_MS);
  }
  heard(true);
  try {
    const response = await apiResponse(path, { ...init, signal: controller.signal });
    const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
    let partial = "";
    let finished = false;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (partial + value).split("\n");
      partial = lines.pop()!;
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line) as StreamEvent;
        if (event.type === "error") throw new ApiError(event.reason === "rate_limited" ? 429 : 500, null, "The server could not finish the answer.");
        if (event.type === "done") finished = true;
        heard(event.type !== "heartbeat");
        onEvent(event);
      }
    }
    if (!finished) throw new Error("The answer stopped before it finished.");
  } finally {
    clearTimeout(slow);
    clearTimeout(stalled);
  }
}
