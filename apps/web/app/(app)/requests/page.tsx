"use client";
import Link from "next/link";
import type { CallerRequest } from "@/lib/agents";
import { useAction } from "@/lib/use-action";
import { usePolled } from "@/lib/use-polled";

const never = () => false;

/** What callers asked the team for. Everything here still needs a person to confirm it. */
export default function RequestsPage() {
  const { data: requests, error, reload } = usePolled<CallerRequest[]>("/api/requests", never);
  const { act, busy, problem } = useAction(reload);

  if (!requests) return <p className={error ? "error" : "note"}>{error ?? "Loading…"}</p>;
  const mark = (id: string, done: boolean) => act(`/api/requests/${id}`, { done }, "PUT");
  const open = requests.filter((r) => !r.handled_at);
  const done = requests.filter((r) => r.handled_at);
  return (
    <>
      <h1>Requests</h1>
      <p className="lead">What callers asked your team for. Confirm each one with the caller, then mark it done.</p>
      <div className="row"><button className="quiet" disabled={busy} onClick={() => reload()}>Check for new requests</button></div>
      {(problem ?? error) && <p className="error" role="alert">{problem ?? error}</p>}
      <h2>Waiting for your team</h2>
      {open.length === 0 && <p className="note">Nothing right now.</p>}
      <div className="stack">{open.map((r) => <Card key={r.id} request={r} busy={busy} mark={mark} />)}</div>
      {done.length > 0 && <h2>Done</h2>}
      <div className="stack">{done.map((r) => <Card key={r.id} request={r} busy={busy} mark={mark} />)}</div>
    </>
  );
}

function Card({ request: r, busy, mark }: { request: CallerRequest; busy: boolean; mark: (id: string, done: boolean) => void }) {
  return (
    <article className="card">
      <p className="note">{new Date(r.created_at).toLocaleString()}{r.phone ? "" : ", test call"}</p>
      <dl className="answers">{Object.entries(r.answers).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <div className="row">
        <button className="quiet" disabled={busy} onClick={() => mark(r.id, !r.handled_at)}>{r.handled_at ? "Open again" : "Mark done"}</button>
        <Link href={`/calls/${r.id}`}>Listen to the call</Link>
        {r.handled_by && <span className="note">Done by {r.handled_by}</span>}
      </div>
    </article>
  );
}
