import type { Agent, AgentDetails, AgentSummary, Conversation, Me, Message, MessageList, Profile, SessionDetails, TrainingSession } from "@/lib/api";

// Sample data in place of the API, to look at the pages locally. A production build never turns it on.
export const demoMode = process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_DEMO_MODE === "true";

type StoredSession = Omit<TrainingSession, "has_report" | "overall_score">;
type DemoData = { profile: Profile; conversations: Conversation[]; messages: Message[]; agents: Agent[]; sessions: StoredSession[] };

const STORAGE_KEY = "backstage.demo";
const MINUTE = 60 * 1000;
const DAY = 24 * 60 * MINUTE;
const SESSION_LIMIT = 10 * MINUTE;

function at(daysAgo: number, minutes = 0) {
  return new Date(Date.now() - daysAgo * DAY + minutes * MINUTE).toISOString();
}

type Line = [Message["role"], string];

/** A finished session with its role-playing conversation and transcript. */
function sampleSession(agent: Agent, number: number, startedAt: string, minutes: number, report: TrainingSession["report"], lines: Line[]) {
  const title = `Session ${String(number).padStart(2, "0")}`;
  const start = new Date(startedAt).getTime();
  const conversation: Conversation = { id: crypto.randomUUID(), type: "role_playing", title, created_at: startedAt, updated_at: startedAt };
  const session: StoredSession = {
    id: crypto.randomUUID(),
    agent_id: agent.id,
    conversation_id: conversation.id,
    title,
    status: "completed",
    started_at: startedAt,
    ended_at: new Date(start + minutes * MINUTE).toISOString(),
    duration_seconds: minutes * 60,
    report,
  };
  const messages: Message[] = [];
  for (const [index, [role, content]] of lines.entries()) {
    messages.push({ id: crypto.randomUUID(), conversation_id: conversation.id, role, content, modality: "voice", created_at: new Date(start + index * 20 * 1000).toISOString() });
  }
  return { conversation, session, messages };
}

function sampleData(): DemoData {
  const omar: Agent = {
    id: "00000000-0000-4000-8000-000000000101",
    name: "Omar",
    role: "Senior AI Engineer",
    persona: "Curious and direct. Speaks calmly, asks short follow-up questions and waits for you to finish.",
    scenario: "A technical interview for a machine learning engineer role at a fintech company.",
    difficulty: "hard",
    avatar: "omar",
    training_objectives: [{ title: "Explain a design choice" }, { title: "Handle a follow-up question" }, { title: "Admit what you don’t know" }],
    language: "English",
    created_at: at(6),
    updated_at: at(6),
  };
  const lina: Agent = {
    id: "00000000-0000-4000-8000-000000000102",
    name: "Lina",
    role: "Hiring manager",
    persona: "Warm but firm about the budget. Mixes Arabic and English like most people in the office.",
    scenario: "Negotiating the salary for a job offer you already want to accept.",
    difficulty: "medium",
    avatar: "mona",
    training_objectives: [{ title: "Justify your salary request" }, { title: "Respond to a counteroffer" }],
    language: "Arabic",
    created_at: at(5),
    updated_at: at(5),
  };
  const karim: Agent = {
    id: "00000000-0000-4000-8000-000000000103",
    name: "Karim",
    role: "Team lead",
    persona: "Friendly and patient. Gets defensive when feedback feels personal.",
    scenario: "Giving a teammate difficult feedback about missed deadlines.",
    difficulty: "easy",
    avatar: "tarek",
    training_objectives: [{ title: "Describe the impact, not the person" }],
    language: "English",
    created_at: at(4),
    updated_at: at(4),
  };

  const conversations: Conversation[] = [
    { id: "00000000-0000-4000-8000-000000000201", type: "general", title: "Interview prep", created_at: at(2), updated_at: at(0, -30) },
    { id: "00000000-0000-4000-8000-000000000202", type: "general", title: "التفاوض على الراتب", created_at: at(3), updated_at: at(3) },
  ];
  const messages: Message[] = [
    { id: "00000000-0000-4000-8000-000000000301", conversation_id: "00000000-0000-4000-8000-000000000201", role: "user", content: "I have a technical interview next month. Can we practice system design?", modality: "text", created_at: at(0, -32) },
    { id: "00000000-0000-4000-8000-000000000302", conversation_id: "00000000-0000-4000-8000-000000000201", role: "assistant", content: "Of course. Omar is set up for that. Start a session with him from My Agents whenever you’re ready.", modality: "text", created_at: at(0, -31) },
    { id: "00000000-0000-4000-8000-000000000303", conversation_id: "00000000-0000-4000-8000-000000000201", role: "user", content: "تمام، وممكن بعدها نتمرن على الـ salary negotiation؟", modality: "voice", created_at: at(0, -30) },
  ];
  const samples = [
    sampleSession(omar, 1, at(3), 7, {
      summary: "You described the system clearly but rushed past the trade-offs, so Omar had to pull them out of you.",
      training_objectives: [
        { title: "Explain a design choice", score: 60, what_worked: "You named the cache straight away, so the design was easy to follow.", what_to_improve: "You never said what you gave up for it. That’s what Omar wanted to hear.", you_said: "I’d put it behind an API with a cache in front.", try_instead: "I’d put a cache in front of the API. It cuts latency, and the price is scores that can be a few minutes stale." },
        { title: "Handle a follow-up question", score: 70, what_worked: "You stayed calm when Omar asked why.", what_to_improve: "You started answering before the question ended.", you_said: null, try_instead: null },
        { title: "Admit what you don’t know", score: 65, what_worked: null, what_to_improve: "When you weren’t sure, you guessed instead of saying what you’d check.", you_said: null, try_instead: null },
      ],
      recommendations: ["Say the trade-off in the same sentence as the choice.", "Let each question finish, then pause for a second before you answer."],
      overall_score: 65,
    }, [["assistant", "Walk me through how you would serve this model."], ["user", "I’d put it behind an API with a cache in front."]]),
    sampleSession(omar, 2, at(1), 9, {
      summary: "Stronger trade-offs. Omar never asked beyond what you knew, so one objective wasn’t tested.",
      training_objectives: [
        { title: "Explain a design choice", score: 78, what_worked: "You named the risk yourself: “The risk is stale scores.”", what_to_improve: "Say how you’d keep the scores fresh enough.", you_said: null, try_instead: null },
        { title: "Handle a follow-up question", score: 66, what_worked: "You answered with a reason, not a guess.", what_to_improve: "You added context before answering the question asked.", you_said: "Repeated requests are common, and it cuts latency.", try_instead: "Because it cuts latency. Most requests repeat within a minute." },
        { title: "Admit what you don’t know", score: null, what_worked: null, what_to_improve: null, you_said: null, try_instead: null },
      ],
      recommendations: ["Lead with the direct answer, then add the context.", "Prepare one way to keep cached scores fresh."],
      overall_score: 72,
    }, [["assistant", "Why a cache?"], ["user", "Repeated requests are common, and it cuts latency. The risk is stale scores."]]),
    // Closed, but the Evaluation Agent hasn't written a report.
    sampleSession(omar, 3, at(0, -90), 8, null, [["assistant", "Let’s talk about monitoring."], ["user", "I’d track drift on the input features first."]]),
    sampleSession(lina, 1, at(1, 60), 6, {
      summary: "The conversation ended before the salary came up.",
      training_objectives: [
        { title: "Justify your salary request", score: null, what_worked: null, what_to_improve: null, you_said: null, try_instead: null },
        { title: "Respond to a counteroffer", score: null, what_worked: null, what_to_improve: null, you_said: null, try_instead: null },
      ],
      recommendations: ["Bring up the salary in your first two minutes."],
      overall_score: null,
    }, [["assistant", "أهلاً! مبروك على العرض. Any questions before we finalize?"], ["user", "Thank you! عندي سؤال عن الـ start date الأول."]]),
  ];
  // Karim has used all five sessions.
  for (let number = 1; number <= 5; number++) {
    samples.push(sampleSession(karim, number, at(4 - number * 0.5), 5, {
      summary: "You kept the feedback about the work.",
      training_objectives: [{ title: "Describe the impact, not the person", score: 70 + number * 4, what_worked: "You opened with the deadlines, not with Karim.", what_to_improve: "Give one concrete example of the impact.", you_said: null, try_instead: null }],
      recommendations: ["Name what the delay changed for the client."],
      overall_score: 70 + number * 4,
    }, [["user", "I want to talk about the last two deadlines."], ["assistant", "Okay… is something wrong?"]]));
  }
  const sessions: StoredSession[] = [];
  for (const sample of samples) {
    conversations.push(sample.conversation);
    sessions.push(sample.session);
    messages.push(...sample.messages);
  }

  return {
    profile: { id: "00000000-0000-4000-8000-000000000001", name: "Fatma Hassan", email: "fatma@example.org", long_term_memory: "Preparing for a machine learning interview at a fintech company.\nPrefers to practice in English, and Arabic for negotiations.", created_at: at(7), updated_at: at(7) },
    conversations,
    messages,
    agents: [omar, lina, karim],
    sessions,
  };
}

function answer(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function refusal(status: number, code: string, message: string) {
  return answer(status, { error: { code, message } });
}

function closeExpiredSessions(data: DemoData) {
  for (const session of data.sessions) {
    const deadline = new Date(session.started_at).getTime() + SESSION_LIMIT;
    if (session.status === "active" && Date.now() > deadline) {
      session.status = "completed";
      session.ended_at = new Date(deadline).toISOString();
      session.duration_seconds = SESSION_LIMIT / 1000;
    }
  }
}

function newestFirst(first: string, second: string) {
  return new Date(second).getTime() - new Date(first).getTime();
}

function withScore(session: StoredSession): TrainingSession {
  return { ...session, has_report: session.report !== null, overall_score: session.report?.overall_score ?? null };
}

/** Answers an API request from sample data kept in this tab, as the API would. */
export async function demoFetch(path: string, init: RequestInit): Promise<Response> {
  // Long enough to see the loading state.
  await new Promise((resolve) => setTimeout(resolve, 350));
  const data: DemoData = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "null") ?? sampleData();
  closeExpiredSessions(data);
  const response = demoAnswer(data, init.method ?? "GET", path.replace("/api/", "").split("/"), init.body);
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  return response;
}

function demoAnswer(data: DemoData, method: string, [resource, id, child]: string[], body: RequestInit["body"]): Response {
  const now = new Date().toISOString();
  const notFound = refusal(404, "NOT_FOUND", "Not found.");

  if (resource === "me" && !id && method === "GET") {
    const general = data.conversations.filter((conversation) => conversation.type === "general");
    const me: Me = { ...data.profile, conversations: general.sort((first, second) => newestFirst(first.updated_at, second.updated_at)) };
    return answer(200, me);
  }
  if (resource === "me" && id === "memory" && method === "DELETE") {
    data.profile.long_term_memory = "";
    return answer(204);
  }

  if (resource === "conversations" && !id && method === "POST") {
    const title = JSON.parse(String(body ?? "{}")).title ?? "New conversation";
    const conversation: Conversation = { id: crypto.randomUUID(), type: "general", title, created_at: now, updated_at: now };
    data.conversations.push(conversation);
    return answer(201, conversation);
  }
  if (resource === "conversations") {
    const conversation = data.conversations.find((item) => item.id === id);
    if (!conversation) return notFound;
    if (child === "messages" && method === "GET") {
      const items = data.messages.filter((message) => message.conversation_id === id);
      const newest = items.flatMap((message) => message.cards ?? []).at(-1);
      const list: MessageList = { items, partner: data.agents.find((agent) => agent.id === newest?.agent_id) ?? null };
      return answer(200, list);
    }
    if (conversation.type !== "general") return notFound;
    if (!child && method === "DELETE") {
      data.conversations = data.conversations.filter((item) => item.id !== id);
      data.messages = data.messages.filter((message) => message.conversation_id !== id);
      return answer(204);
    }
    if (child === "messages" || child === "voice") return refusal(501, "AGENT_NOT_READY", "The General Assistant can’t reply yet.");
  }

  if (resource === "agents" && !id && method === "GET") {
    const items: AgentSummary[] = data.agents.map((agent) => {
      const sessions = data.sessions.filter((session) => session.agent_id === agent.id);
      const scores = sessions.flatMap((session) => session.report?.overall_score ?? []);
      return { ...agent, session_count: sessions.length, best_score: scores.length ? Math.max(...scores) : null };
    });
    return answer(200, { items });
  }
  if (resource === "agents") {
    const agent = data.agents.find((item) => item.id === id);
    if (!agent) return notFound;
    const agentSessions = data.sessions.filter((session) => session.agent_id === id);
    if (!child && method === "GET") {
      const sessions = agentSessions.sort((first, second) => newestFirst(first.started_at, second.started_at)).map(withScore);
      const details: AgentDetails = { ...agent, sessions };
      return answer(200, details);
    }
    if (!child && method === "DELETE") {
      const transcripts = agentSessions.map((session) => session.conversation_id);
      data.agents = data.agents.filter((item) => item.id !== id);
      data.sessions = data.sessions.filter((session) => session.agent_id !== id);
      data.conversations = data.conversations.filter((conversation) => !transcripts.includes(conversation.id));
      data.messages = data.messages.filter((message) => !transcripts.includes(message.conversation_id));
      return answer(204);
    }
    if (child === "sessions" && method === "POST") {
      if (agentSessions.length >= 5) return refusal(409, "SESSION_LIMIT_REACHED", "This agent has used all five sessions.");
      const title = `Session ${String(agentSessions.length + 1).padStart(2, "0")}`;
      const conversation: Conversation = { id: crypto.randomUUID(), type: "role_playing", title, created_at: now, updated_at: now };
      const session: StoredSession = { id: crypto.randomUUID(), agent_id: agent.id, conversation_id: conversation.id, title, status: "active", started_at: now, ended_at: null, duration_seconds: null, report: null };
      data.conversations.push(conversation);
      data.sessions.push(session);
      return answer(201, withScore(session));
    }
  }

  if (resource === "sessions") {
    const session = data.sessions.find((item) => item.id === id);
    if (!session) return notFound;
    if (!child && method === "GET") {
      const agent = data.agents.find((item) => item.id === session.agent_id)!;
      const messages = data.messages.filter((message) => message.conversation_id === session.conversation_id);
      const details: SessionDetails = { ...withScore(session), agent, messages };
      return answer(200, details);
    }
    if (child === "end" && method === "POST") {
      if (session.status === "active") {
        const ended = Math.min(Date.now(), new Date(session.started_at).getTime() + SESSION_LIMIT);
        session.status = "abandoned";
        session.ended_at = new Date(ended).toISOString();
        session.duration_seconds = Math.floor((ended - new Date(session.started_at).getTime()) / 1000);
      }
      return answer(200, withScore(session));
    }
  }

  return notFound;
}
