export type Turn = { who: "you" | "ruth" | "inspector"; text: string; turn: number };

export type Push = {
  question: string;
  quote: string;
  how: "implied" | "presupposed" | "asserted" | "suggested" | "pressed";
  turn: number;
  at: number;
  until: number;
};

export type Detail = {
  id: string;
  text: string;
  mark: string;
  claim: string;
  stage: "maybe" | "think" | "sure";
  pushes: Push[];
};

export type Reveal = {
  first: string[];
  now: string[];
  also: string[];
  details: Detail[];
  found: number;
  total: number;
  questions: number;
  lead: string;
};

export type Call = {
  code: string;
  channel: "phone" | "browser" | "typed";
  status: "waiting" | "live" | "closing" | "ended";
  case: { id: string; title: string; summary: string; place: string };
  transcript: Turn[];
  questions_left: number;
  reveal: Reveal | null;
  recording: boolean;
  next_case: string;
};

export type Site = { phone_number: string; browser_calls: boolean; model: string };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(path, {
      ...init,
      headers: init?.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  const text = await reply.text();
  const body = text && reply.headers.get("Content-Type")?.includes("json") ? JSON.parse(text) : undefined;
  if (!reply.ok) {
    const detail = typeof body?.detail === "string" ? body.detail : "Something went wrong. Try again.";
    throw new ApiError(reply.status, detail);
  }
  return body as T;
}

export const getSite = () => request<Site>("/api/site");
export const getCall = (code: string) => request<Call>(`/api/calls/${code}`);
export const getPass = () => request<{ code: string; token: string }>("/api/pass", { method: "POST" });
export const startTyped = (caseId: string) =>
  request<{ code: string }>("/api/calls", { method: "POST", body: JSON.stringify({ case: caseId }) });
export const ask = (code: string, text: string) =>
  request<void>(`/api/calls/${code}/ask`, { method: "POST", body: JSON.stringify({ text }) });
export const forget = (code: string) => request<void>(`/api/calls/${code}`, { method: "DELETE" });
