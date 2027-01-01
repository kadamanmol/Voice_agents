"use client";
import { useCallback, useState } from "react";
import { useMe, type Role } from "@/lib/me";
import { useAction } from "@/lib/use-action";
import { usePolled } from "@/lib/use-polled";
import { Choices, SignOut } from "../start";

type Account = {
  people: { id: string; name: string; email: string; role: Role }[];
  invitations: { id: string; email: string; role: Role; expires_at: string }[];
  actions: { who: string; what: string; at: string }[];
};
const ROLES: Record<Role, string> = { owner: "Owner", member: "Member" };
const never = () => false;

export default function AccountPage() {
  const { me, reload: reloadMe } = useMe();
  const { data: account, error, reload } = usePolled<Account>("/api/account", never);
  const both = useCallback(async () => { await Promise.all([reload(), reloadMe()]); }, [reload, reloadMe]);
  const { act, busy, problem } = useAction(both);
  const [key, setKey] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("member");

  if (!account) return <p className={error ? "error" : "note"}>{error ?? "Loading…"}</p>;
  return (
    <>
      <h1>{me.businesses.find((b) => b.id === me.business)?.name}</h1>
      {(problem ?? error) && <p className="error" role="alert">{problem ?? error}</p>}

      <h2>Retell</h2>
      <div className="card stack">
        <p>{me.connected ? "Connected." : "Not connected yet."}{!me.owner && " Only an owner can change this."}</p>
        {me.owner && (
          <form className="stack" onSubmit={async (e) => { e.preventDefault(); if (await act("/api/account/retell", { key }, "PUT")) setKey(""); }}>
            <label>{me.connected ? "New Retell API key" : "Retell API key"}<input type="password" value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" required /></label>
            <p className="note">We encrypt the key and never show it again.</p>
            <div className="row">
              <button disabled={busy}>{me.connected ? "Replace key" : "Connect Retell"}</button>
              {me.connected && <button type="button" className="quiet" disabled={busy} onClick={() => act("/api/account/retell", undefined, "DELETE")}>Disconnect</button>}
            </div>
          </form>
        )}
      </div>

      <h2>People</h2>
      <p className="note">Owners approve new versions, move calls, and manage people and the Retell key. Members do everything else, and can always send calls back to the old version.</p>
      <ul className="list">
        {account.people.map((p) => (
          <li key={p.id} className="person">
            <span><strong>{p.name}</strong><br />{p.email}, {ROLES[p.role].toLowerCase()}</span>
            {me.owner && p.email !== me.email && <button className="quiet" disabled={busy} onClick={() => window.confirm(`Remove ${p.name} from this business?`) && act(`/api/account/people/${p.id}`, undefined, "DELETE")}>Remove</button>}
          </li>
        ))}
        {account.invitations.map((i) => (
          <li key={i.id} className="person">
            <span>{i.email}, invited as {ROLES[i.role].toLowerCase()}<br /><span className="note">Ends {new Date(i.expires_at).toLocaleDateString()}</span></span>
            {me.owner && <button className="quiet" disabled={busy} onClick={() => act(`/api/account/invitations/${i.id}`, undefined, "DELETE")}>Cancel</button>}
          </li>
        ))}
      </ul>
      {me.owner && (
        <form className="card stack" onSubmit={async (e) => { e.preventDefault(); if (await act("/api/account/invitations", { email, role })) setEmail(""); }}>
          <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
          <label>Role
            <select value={role} onChange={(e) => setRole(e.target.value as Role)}><option value="member">Member</option><option value="owner">Owner</option></select>
          </label>
          <p className="note">We don&apos;t send an email yet. Ask them to sign in here with this address, and they will see the invitation.</p>
          <div><button disabled={busy}>Invite</button></div>
        </form>
      )}

      {account.actions.length > 0 && (
        <>
          <h2>Activity</h2>
          <ul className="list">
            {account.actions.map((a, i) => <li key={i}><p>{a.what}<br /><span className="note">{a.who}, {new Date(a.at).toLocaleString()}</span></p></li>)}
          </ul>
        </>
      )}

      <h2>Your other businesses</h2>
      <Choices act={act} busy={busy} />
      <p className="footer"><span>Signed in as {me.email}.</span><SignOut /></p>
    </>
  );
}
