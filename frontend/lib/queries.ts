import { QueryClient, queryOptions } from "@tanstack/react-query";
import { api, ApiError, type AgentDetails, type AgentSummary, type List, type Me, type MessageList, type SessionDetails } from "@/lib/api";
import { reportPending } from "@/lib/sessions";

const FRESH_MS = 30 * 1000;
const REPORT_POLL_MS = 4000;

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: FRESH_MS,
        // A refusal such as "not found" would only be refused again.
        retry: (failures, error) => failures < 2 && !(error instanceof ApiError && error.status < 500),
      },
    },
  });
}

/** Everything the browser caches: the name it is kept under, and how to load it. */
export const queries = {
  me: () => queryOptions({ queryKey: ["me"], queryFn: () => api<Me>("/api/me") }),
  agents: () => queryOptions({ queryKey: ["agents", "list"], queryFn: async () => (await api<List<AgentSummary>>("/api/agents")).items }),
  // The voice worker writes the report, so the browser has to ask until it is there.
  agent: (id: string) => queryOptions({
    queryKey: ["agents", "details", id],
    queryFn: () => api<AgentDetails>(`/api/agents/${id}`),
    refetchInterval: ({ state }) => state.data?.sessions.some((session) => reportPending(session, state.dataUpdatedAt)) ? REPORT_POLL_MS : false,
  }),
  session: (id: string) => queryOptions({
    queryKey: ["sessions", id],
    queryFn: () => api<SessionDetails>(`/api/sessions/${id}`),
    refetchInterval: ({ state }) => state.data && reportPending(state.data, state.dataUpdatedAt) ? REPORT_POLL_MS : false,
  }),
  messages: (conversationId: string) => queryOptions({ queryKey: ["messages", conversationId], queryFn: () => api<MessageList>(`/api/conversations/${conversationId}/messages`) }),
};

/** Loads an agent or a session early, when the pointer reaches its link. The page itself reports a failure. */
export function preloadAgent(client: QueryClient, id: string) {
  client.query(queries.agent(id)).catch(() => {});
}

export function preloadSession(client: QueryClient, id: string) {
  client.query(queries.session(id)).catch(() => {});
}

/** After an agent is created or edited. The list reloads even off screen, so it is ready when opened. */
export function agentsChanged(client: QueryClient) {
  return Promise.all([
    client.invalidateQueries({ queryKey: queries.agents().queryKey, refetchType: "all" }),
    client.invalidateQueries({ queryKey: ["agents", "details"] }),
  ]);
}

/** After a session starts or ends, or its report arrives: counts and scores change with it. */
export function sessionsChanged(client: QueryClient) {
  return Promise.all([client.invalidateQueries({ queryKey: ["agents"] }), client.invalidateQueries({ queryKey: ["sessions"] })]);
}

/** After an agent is deleted: it and its sessions disappear at once, then the list reloads. */
export function removeAgent(client: QueryClient, id: string) {
  client.setQueryData(queries.agents().queryKey, (agents) => agents?.filter((agent) => agent.id !== id));
  client.removeQueries({ queryKey: queries.agent(id).queryKey });
  client.removeQueries({ queryKey: ["sessions"], predicate: ({ state }) => (state.data as SessionDetails | undefined)?.agent_id === id });
  void client.invalidateQueries({ queryKey: queries.agents().queryKey, refetchType: "all" });
}

/** Changes the profile or the conversations list in place. */
export function updateMe(client: QueryClient, change: (me: Me) => Me) {
  const { queryKey } = queries.me();
  const reloading = client.isFetching({ queryKey }) > 0;
  client.setQueryData(queryKey, (me) => me && change(me));
  // A reload that began before this change would bring the old copy back, so start it again.
  if (reloading) void client.invalidateQueries({ queryKey });
}

/** What to show for a failed load. A copy already on screen stays, unless the thing is gone. */
export function loadFailure(error: unknown, data: unknown): "missing" | "error" | null {
  if (error instanceof ApiError && error.status === 404) return "missing";
  return error && data === undefined ? "error" : null;
}
