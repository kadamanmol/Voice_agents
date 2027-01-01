"use client";
import { useRef, useState, type FormEvent } from "react";
import { request } from "@/lib/calls";

export function Upload({ onDone }: { onDone: () => void }) {
  const form = useRef<HTMLFormElement>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const files = data.getAll("files") as File[];
    setSending(true);
    setMessage(null);
    const problems: string[] = [];
    for (const file of files) {
      const body = new FormData();
      body.set("file", file);
      body.set("agent_side", data.get("agent_side") as string);
      body.set("language", data.get("language") as string);
      try {
        await request("/api/calls", { method: "POST", body });
      } catch (error) {
        problems.push(`${file.name}: ${(error as Error).message}`);
      }
    }
    setSending(false);
    setMessage(problems.join(" ") || null);
    if (!problems.length) form.current?.reset();
    onDone();
  }

  return (
    <form ref={form} className="card upload" onSubmit={submit}>
      <label className="wide">
        Recordings
        <input type="file" name="files" accept="audio/*,video/mp4,.wav,.mp3,.m4a,.ogg,.flac,.webm" multiple required />
      </label>
      <label>
        Agent is on
        <select name="agent_side" defaultValue="right">
          <option value="right">Right channel (Retell)</option>
          <option value="left">Left channel</option>
        </select>
      </label>
      <label>
        Language
        <select name="language" defaultValue="en">
          <option value="en">English</option>
          <option value="hi">Hindi or Hinglish (timing only)</option>
        </select>
      </label>
      <button disabled={sending}>{sending ? "Uploading…" : "Score recordings"}</button>
      <p className="note wide">The caller and the agent must be on separate channels. Recordings are deleted after 30 days.</p>
      {message && <p className="error wide" role="alert">{message}</p>}
    </form>
  );
}
