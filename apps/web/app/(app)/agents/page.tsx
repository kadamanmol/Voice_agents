"use client";
import Link from "next/link";
import { useMe } from "@/lib/me";
import { usePolled } from "@/lib/use-polled";

const never = () => false;

export default function Agents() {
  const { me } = useMe();
  if (me.connected) return <List />;
  return (
    <>
      <h1>Connect your Retell account</h1>
      <p className="lead">We read your agents and their calls. Nothing changes until an owner approves it.</p>
      {me.local ? <p>Set <code>RETELL_API_KEY</code> and start the app again.</p> : <Link className="button" href="/account">Go to your account</Link>}
    </>
  );
}

function List() {
  const { data: agents, error } = usePolled<{ id: string; name: string }[]>("/api/agents", never);
  return (
    <>
      <h1>Your Retell agents</h1>
      <p className="lead">Pick an agent to score its calls and improve it. Nothing goes live without approval.</p>
      <p><Link className="button" href="/agents/new">Set up a new agent</Link></p>
      {error && <p className="error" role="alert">{error}</p>}
      {!agents && !error && <p className="note">Loading…</p>}
      {agents?.length === 0 && <p className="note">This Retell account has no voice agents.</p>}
      <ul className="list">
        {agents?.map((agent) => <li key={agent.id}><Link href={`/agents/${agent.id}`}>{agent.name}</Link></li>)}
      </ul>
    </>
  );
}
