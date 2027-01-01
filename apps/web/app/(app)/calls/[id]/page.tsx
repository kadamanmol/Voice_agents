"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { isOpen, request, type CallDetail } from "@/lib/calls";
import { usePolled } from "@/lib/use-polled";
import { Report } from "./report";

export default function CallPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const path = `/api/calls/${id}`;
  const { data: call, error } = usePolled<CallDetail>(path, isOpen);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  async function remove() {
    if (!window.confirm("Delete this recording and its report? This cannot be undone.")) return;
    try {
      await request(path, { method: "DELETE" });
      router.push(call?.agent_id ? `/agents/${call.agent_id}` : "/");
    } catch (problem) {
      setDeleteError((problem as Error).message);
    }
  }

  if (!call) return <p className={error ? "error" : "note"}>{error ?? "Loading…"}</p>;
  return (
    <>
      <p>{call.agent_id ? <Link href={`/agents/${call.agent_id}`}>Back to the agent</Link> : <Link href="/">All recordings</Link>}</p>
      <h1 className="file">{call.name}</h1>
      {isOpen(call) && <p role="status">Scoring this call. It can take a few minutes. This page updates by itself.</p>}
      {call.status === "failed" && <p className="error" role="alert">{call.problem}</p>}
      {call.report && <Report call={call} report={call.report} />}
      <p className="footer">
        <span>This call is deleted on {new Date(call.delete_after).toLocaleDateString()}.</span>
        <button className="quiet" onClick={remove}>Delete now</button>
      </p>
      {deleteError && <p className="error" role="alert">{deleteError}</p>}
    </>
  );
}
