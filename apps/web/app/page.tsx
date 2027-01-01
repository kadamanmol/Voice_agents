"use client";
import Link from "next/link";
import { isOpen, STATUS, type CallSummary } from "@/lib/calls";
import { usePolled } from "@/lib/use-polled";
import { Upload } from "./upload";

const anyOpen = (calls: CallSummary[]) => calls.some(isOpen);

export default function Home() {
  const { data: calls, error, reload } = usePolled<CallSummary[]>("/api/calls", anyOpen);
  return (
    <>
      <h1>What makes your voice agent sound robotic?</h1>
      <p className="lead">Upload real calls. See each moment that gives the agent away, and listen to it.</p>
      <Upload onDone={reload} />
      <h2>Calls</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {!calls && !error && <p className="note">Loading…</p>}
      {calls?.length === 0 && <p className="note">No calls yet.</p>}
      {calls && calls.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr><th>Recording</th><th>Status</th><th className="num">Usual reply</th><th className="num">Talked over caller</th></tr>
            </thead>
            <tbody>
              {calls.map((call) => (
                <tr key={call.id}>
                  <td><Link href={`/calls/${call.id}`}>{call.name}</Link></td>
                  <td>{STATUS[call.status]}</td>
                  <td className="num">{call.metrics?.reply_delay_median != null ? `${call.metrics.reply_delay_median.toFixed(1)} s` : "–"}</td>
                  <td className="num">{call.metrics?.caller_cut_offs ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
