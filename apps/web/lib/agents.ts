export type Change = {
  id: string;
  part: "agent" | "llm";
  setting: string;
  action: "set" | "add";
  before: string | number | null;
  after: string | number;
  why: string;
};
export type VersionScores = {
  version: number;
  calls: number;
  scored: number;
  reply_delay_median: number | null;
  reply_delay_p95: number | null;
  cut_off_rate: number | null;
  early_hangups: number;
};
export type Comparison = { measure: string; label: string; old: number | null; new: number | null; target: number; ok: boolean };
export type Release = {
  id: string;
  /** Null for the first version of a new agent. */
  old_version: number | null;
  new_version: number;
  changes: Change[];
  status: "testing" | "approved" | "live" | "finished" | "returned" | "dropped";
  approved_by: string | null;
  numbers: Record<string, { share: number }>;
  comparison: Comparison[];
  blockers: string[];
};
export type Agent = {
  id: string;
  name: string;
  version: number | null;
  script_editable: boolean;
  numbers: string[];
  free_numbers: string[];
  waiting: number;
  versions: VersionScores[];
  calls: { id: string; version: number; phone: boolean; early_hangup: boolean; status: "waiting" | "working" | "done" | "failed"; created_at: string }[];
  suggestions: Change[];
  problem: string | null;
  release: Release | null;
  actions: { who: string; what: string; at: string }[];
};

export type CallerRequest = {
  id: string;
  agent_id: string;
  answers: Record<string, string>;
  phone: boolean;
  created_at: string;
  handled_by: string | null;
  handled_at: string | null;
};

const SETTINGS: Record<string, string> = {
  responsiveness: "How soon the agent answers",
  interruption_sensitivity: "How easily the agent stops talking",
  begin_message: "Greeting",
  general_prompt: "Script",
};
export const settingName = (setting: string) => SETTINGS[setting] ?? setting;

export function measure(name: string, value: number | null): string {
  if (value == null) return "–";
  if (name.endsWith("_rate")) return `${(value * 100).toFixed(value && value < 0.1 ? 1 : 0)}%`;
  if (name.startsWith("reply_delay")) return `${value.toFixed(1)} s`;
  return String(value);
}

export const isOpenRelease = (release: Release | null) =>
  release !== null && ["testing", "approved", "live"].includes(release.status);
