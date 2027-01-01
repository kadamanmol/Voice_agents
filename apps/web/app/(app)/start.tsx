"use client";
import { useState } from "react";
import { useMe } from "@/lib/me";
import { useAction } from "@/lib/use-action";

/** Join or create a business. Shown until the person has one. */
export function Start() {
  const { me, reload } = useMe();
  const { act, busy, problem } = useAction(reload);
  return (
    <>
      <h1>Welcome, {me.name}</h1>
      {problem && <p className="error" role="alert">{problem}</p>}
      <Choices act={act} busy={busy} />
      <p className="footer"><span>Signed in as {me.email}.</span><SignOut /></p>
    </>
  );
}

export function Choices({ act, busy }: { act: ReturnType<typeof useAction>["act"]; busy: boolean }) {
  const { me } = useMe();
  const [name, setName] = useState("");
  const others = me.businesses.filter((b) => b.id !== me.business);
  return (
    <div className="stack">
      {me.invitations.map((i) => (
        <div key={i.id} className="card row">
          <span>You are invited to <strong>{i.business}</strong>.</span>
          <button disabled={busy} onClick={() => act(`/api/invitations/${i.id}/accept`)}>Join</button>
        </div>
      ))}
      {others.map((b) => (
        <div key={b.id} className="card row">
          <strong>{b.name}</strong>
          <button className="quiet" disabled={busy} onClick={() => act(`/api/businesses/${b.id}/open`)}>Open</button>
        </div>
      ))}
      <form className="card stack" onSubmit={async (e) => { e.preventDefault(); if (await act("/api/businesses", { name })) setName(""); }}>
        <label>Name of your business<input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} autoComplete="organization" required /></label>
        <div><button disabled={busy}>Create business</button></div>
      </form>
    </div>
  );
}

export function SignOut() {
  const { act, busy } = useAction(async () => window.location.assign("/login"));
  return <button className="quiet" disabled={busy} onClick={() => act("/api/auth/logout")}>Sign out</button>;
}
