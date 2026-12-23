import { createClient } from "@/lib/supabase/client";
import { demoFetch, demoMode } from "@/lib/demo";

// The shapes the API returns; see /api/docs.
export type Profile = { id: string; name: string | null; email: string | null; long_term_memory: string; created_at: string; updated_at: string };
export type Conversation = { id: string; type: "general" | "role_playing"; title: string; created_at: string; updated_at: string };
export type Message = { id: string; conversation_id: string; role: "user" | "assistant" | "tool"; content: string; modality: "voice" | "text"; created_at: string };
export type Agent = { id: string; name: string; role: string; persona: string; scenario: string; difficulty: "easy" | "medium" | "hard"; training_objectives: { title: string }[]; language: string; created_at: string; updated_at: string };
// A null score means the session gave no chance to show that objective.
export type Report = { summary: string; training_objectives: { title: string; score: number | null; feedback: string }[]; overall_score: number | null };
export type TrainingSession = { id: string; agent_id: string; conversation_id: string; title: string; status: "active" | "completed" | "abandoned"; started_at: string; ended_at: string | null; duration_seconds: number | null; report: Report | null };
export type List<T> = { items: T[] };

// The same codes as `ErrorCode` in backend/src/backstage/errors.py.
export type ErrorCode = "UNAUTHORIZED" | "NOT_FOUND" | "BAD_REQUEST" | "VALIDATION_ERROR" | "SESSION_LIMIT_REACHED" | "AGENT_NOT_READY" | "INTERNAL_ERROR";

/** A failed request: the HTTP status, and the server's own code and message when it sent them. */
export class ApiError extends Error {
  constructor(readonly status: number, readonly code: ErrorCode | null, message: string) {
    super(message);
  }
}

/** What to tell the user about a failure. `action` says what failed, for errors with no better reason. */
export function describeError(error: unknown, action: string): string {
  if (error instanceof ApiError && error.status === 401) return "Your session has ended. Please sign in again.";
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
