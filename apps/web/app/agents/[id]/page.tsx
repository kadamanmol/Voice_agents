"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { isOpenRelease, measure, type Agent } from "@/lib/agents";
import { request, STATUS } from "@/lib/calls";
import { usePolled } from "@/lib/use-polled";
import { ReleasePanel } from "./release";
import { Suggestions } from "./suggestions";

const scoring = (agent: Agent) => agent.waiting > 0;

/** Sends one request at a time, then reloads the page's data. */
export type Act = (path: string, body?: unknown) => Promise<void>;

export default function AgentPage() {
  const { id } = useParams<{ id: string }>();
  const { data: agent, error, reload } = usePolled<Agent>(`/api/agents/${id}`, scoring);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const act: Act = async (path, body) => {
    setBusy(true);
    setProblem(null);
    try {
      await request(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (failure) {
      setProblem((failure as Error).message);
    }
    await reload();
    setBusy(false);
  };

  if (!agent) return <p className={error ? "error" : "note"}>{error ?? "Loading…"}</p>;
  const open = isOpenRelease(agent.release);
  return (
    <>
      <p><Link href="/agents">All agents</Link></p>
      <h1 className="file">{agent.name}</h1>
      <p className="lead">
        {agent.numbers.length ? `Answers ${agent.numbers.join(", ")}.` : "No phone number uses this agent."}
      </p>
      <div className="row">
        <button disabled={busy} onClick={() => act(`/api/agents/${id}/calls`)}>Get recent calls</button>
        {agent.waiting > 0 && <span role="status">Scoring {agent.waiting} {agent.waiting === 1 ? "call" : "calls"}…</span>}
      </div>
      {(problem ?? error) && <p className="error" role="alert">{problem ?? error}</p>}
      {agent.problem && <p className="error">{agent.problem}</p>}

      {agent.release && <ReleasePanel release={agent.release} numbers={agent.numbers} busy={busy} act={act} />}
      {!open && <Suggestions key={agent.suggestions.map((c) => c.id).join()} agent={agent} busy={busy} act={act} />}

      <h2>Scores by version</h2>
      {agent.versions.length === 0 && <p className="note">No calls yet. Get recent calls to see the scores.</p>}
      {agent.versions.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr><th>Version</th><th className="num">Calls</th><th className="num">Usual reply</th><th className="num">Slowest replies</th><th className="num">Talked over caller</th><th className="num">Early hang-ups</th></tr>
            </thead>
            <tbody>
              {agent.versions.map((v) => (
                <tr key={v.version}>
                  <td>{v.version}{v.version === agent.version ? (agent.numbers.length ? " (in use)" : " (newest)") : ""}</td>
                  <td className="num">{v.calls}</td>
                  <td className="num">{measure("reply_delay_median", v.reply_delay_median)}</td>
                  <td className="num">{measure("reply_delay_p95", v.reply_delay_p95)}</td>
                  <td className="num">{measure("cut_off_rate", v.cut_off_rate)}</td>
                  <td className="num">{v.early_hangups}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {agent.calls.length > 0 && (
        <>
          <h2>Calls</h2>
          <ul className="list">
            {agent.calls.map((call) => (
              <li key={call.id}>
                <Link href={`/calls/${call.id}`}>
                  {new Date(call.created_at).toLocaleString()}, version {call.version}, {call.phone ? "phone" : "web test"}
                  {call.status === "done" ? "" : ` (${STATUS[call.status].toLowerCase()})`}
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}

      {agent.actions.length > 0 && (
        <>
          <h2>History</h2>
          <ul className="list">
            {agent.actions.map((a, i) => (
              <li key={i}><p>{a.what}<br /><span className="note">{a.who}, {new Date(a.at).toLocaleString()}</span></p></li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
