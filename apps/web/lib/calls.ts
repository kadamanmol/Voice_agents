export type Turn = { speaker: "agent" | "caller"; start: number; end: number; text: string };
export type Finding = { kind: string; start: number; end: number; evidence: string };
export type Metrics = {
  reply_delay_median: number | null;
  reply_delay_p95: number | null;
  caller_cut_offs: number;
  stopped_for_acknowledgement: number;
  longest_sentence_words: number | null;
  stock_phrases: number | null;
  turns_with_several_questions: number | null;
};
export type CallSummary = {
  id: string;
  name: string;
  language: "en" | "hi";
  status: "waiting" | "working" | "done" | "failed";
  problem: string | null;
  created_at: string;
  delete_after: string;
  agent_id: string | null;
  metrics?: Metrics | null;
};
export type CallDetail = CallSummary & {
  report: { metrics: Metrics; findings: Finding[]; turns: Turn[]; } | null;
  answers: Record<string, string> | null;
};

export const LIMITS = { middleReply: 1.2, slowReply: 2.5, sentenceWords: 20 };

const KINDS: Record<string, { title: string; quote: boolean }> = {
  slow_reply: { title: "Slow reply", quote: false },
  caller_cut_off: { title: "The agent talked over the caller", quote: true },
  stopped_for_acknowledgement: { title: "The agent stopped when the caller only said", quote: true },
  long_sentence: { title: "Long sentence", quote: true },
  stock_phrase: { title: "Stock phrase", quote: true },
  written_form: { title: "Written form that may be read out oddly", quote: true },
  several_questions: { title: "Several questions at once", quote: true },
};

export const kindTitle = (kind: string) => KINDS[kind]?.title ?? kind;
export const evidence = (f: Finding) => (KINDS[f.kind]?.quote ? `“${f.evidence}”` : f.evidence);

export const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

export const isOpen = (call: Pick<CallSummary, "status">) => call.status === "waiting" || call.status === "working";

export const STATUS = { waiting: "Waiting", working: "Scoring", done: "Ready", failed: "Could not be scored" };

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options).catch(() => null);
  if (!response) throw new Error("The server could not be reached. Try again.");
  if (response.status === 401) window.location.assign("/login");
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Something went wrong. Try again.");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
