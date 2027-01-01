"use client";
import Link from "next/link";
import { usePolled } from "@/lib/use-polled";

const never = () => false;

export default function Agents() {
  const { data: agents, error } = usePolled<{ id: string; name: string }[]>("/api/agents", never);
  return (
    <>
      <h1>Your Retell agents</h1>
      <p className="lead">Pick an agent to score its calls and improve it. Nothing goes live without approval.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!agents && !error && <p className="note">Loading…</p>}
      {agents?.length === 0 && <p className="note">This Retell account has no voice agents.</p>}
      <ul className="list">
        {agents?.map((agent) => <li key={agent.id}><Link href={`/agents/${agent.id}`}>{agent.name}</Link></li>)}
      </ul>
    </>
  );
}
