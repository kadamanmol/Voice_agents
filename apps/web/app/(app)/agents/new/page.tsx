"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { request } from "@/lib/calls";
import { useMe } from "@/lib/me";
import { usePolled } from "@/lib/use-polled";

type Options = {
  packs: { id: string; name: string; request: string; ask: string[] }[];
  languages: { id: string; name: string; voices: { id: string; name: string }[] }[];
};
type Preview = { greeting: string; script: string };
const never = () => false;

export default function NewAgent() {
  const { data: options, error } = usePolled<Options>("/api/setup", never);
  if (!options) return <p className={error ? "error" : "note"}>{error ?? "Loading…"}</p>;
  return <SetupForm options={options} />;
}

function SetupForm({ options }: { options: Options }) {
  const { me } = useMe();
  const router = useRouter();
  const [form, setForm] = useState({
    business: me.local ? "" : (me.businesses.find((b) => b.id === me.business)?.name ?? ""),
    agent: "Maya",
    pack: options.packs[0].id,
    language: options.languages[0].id,
    voice: options.languages[0].voices[0].id,
    ask: options.packs[0].ask.join("\n"),
    facts: "",
    notice: "This call is recorded.",
    person: "",
  });
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  // Any change makes the preview out of date.
  const change = (part: Partial<typeof form>) => { setForm({ ...form, ...part }); setPreview(null); };
  const pack = options.packs.find((p) => p.id === form.pack)!;
  const language = options.languages.find((l) => l.id === form.language)!;

  const body = () => ({
    ...form,
    ask: form.ask.split("\n").map((a) => a.trim()).filter(Boolean),
    person: form.person.replace(/[\s()-]/g, "") || null,
  });

  async function send<T>(path: string, data: unknown, then: (result: T) => void) {
    setBusy(true);
    setProblem(null);
    try {
      then(await request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }));
    } catch (failure) {
      setProblem((failure as Error).message);
    }
    setBusy(false);
  }

  const show = (event: FormEvent) => { event.preventDefault(); void send<Preview>("/api/setup/preview", body(), setPreview); };
  const create = () => send<{ id: string }>("/api/agents", { ...body(), greeting: preview!.greeting }, ({ id }) => router.push(`/agents/${id}`));

  return (
    <>
      <p><Link href="/agents">All agents</Link></p>
      <h1>Set up a new agent</h1>
      <p className="lead">It answers simple questions and takes a {pack.request}. Your team confirms it afterwards.</p>
      <form className="card stack" onSubmit={show}>
        <label>Kind of business
          <select value={form.pack} onChange={(e) => change({ pack: e.target.value, ask: options.packs.find((p) => p.id === e.target.value)!.ask.join("\n") })}>
            {options.packs.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label>Business name, as it should be spoken<input value={form.business} onChange={(e) => change({ business: e.target.value })} maxLength={80} required /></label>
        <label>Name of the assistant<input value={form.agent} onChange={(e) => change({ agent: e.target.value })} maxLength={30} required /></label>
        <label>Language
          <select value={form.language} onChange={(e) => change({ language: e.target.value, voice: options.languages.find((l) => l.id === e.target.value)!.voices[0].id })}>
            {options.languages.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </label>
        <label>Voice
          <select value={form.voice} onChange={(e) => change({ voice: e.target.value })}>
            {language.voices.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
        </label>
        <label>What to ask the caller, one per line<textarea rows={5} value={form.ask} onChange={(e) => change({ ask: e.target.value })} required /></label>
        <label>Facts it may tell callers<textarea rows={6} value={form.facts} onChange={(e) => change({ facts: e.target.value })} maxLength={5000} placeholder="Opening hours, address, services, prices" /></label>
        <label>Phone number for callers who want a person<input type="tel" value={form.person} onChange={(e) => change({ person: e.target.value })} placeholder="+1 555 010 0000" pattern="\+[0-9\s\(\)\-]{7,20}" title="Start with + and the country code" /></label>
        <p className="note">Without a number, it offers a call back instead.</p>
        <label>Call notice<input value={form.notice} onChange={(e) => change({ notice: e.target.value })} maxLength={300} /></label>
        <p className="note">Many places require you to tell callers about recording and outside AI tools. Check the wording for where your callers are.</p>
        <div><button disabled={busy}>Show the script</button></div>
      </form>
      {problem && <p className="error" role="alert">{problem}</p>}
      {preview && (
        <section>
          <h2>Check it before you create it</h2>
          <div className="card stack">
            <label>Greeting<textarea rows={3} value={preview.greeting} onChange={(e) => setPreview({ ...preview, greeting: e.target.value.replace(/\n/g, " ") })} maxLength={500} /></label>
            <details><summary>Full script</summary><pre className="script">{preview.script}</pre></details>
            <p className="note">This creates the agent in Retell without a phone number, so nobody can call it yet.</p>
            <div><button disabled={busy || !me.connected} onClick={create}>Create agent</button></div>
            {!me.connected && <p>Connect your Retell account first.</p>}
          </div>
        </section>
      )}
    </>
  );
}
