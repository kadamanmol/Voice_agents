"use client";
import { useState } from "react";
import { measure, settingName, type Release } from "@/lib/agents";
import { useMe } from "@/lib/me";
import type { Act } from "@/lib/use-action";

const TITLES: Record<Release["status"], (r: Release) => string> = {
  testing: (r) => `Version ${r.new_version} is being tested`,
  approved: (r) => `Version ${r.new_version} is approved, and no calls use it yet`,
  live: (r) => `Version ${r.new_version} is taking calls`,
  finished: (r) => `Version ${r.new_version} is now the normal version`,
  returned: (r) => `Calls went back to version ${r.old_version}`,
  dropped: (r) => `Version ${r.new_version} was dropped`,
};

type Props = { release: Release; numbers: string[]; busy: boolean; act: Act };

export function ReleasePanel({ release, numbers, busy, act }: Props) {
  const path = `/api/releases/${release.id}`;
  const open = ["testing", "approved", "live"].includes(release.status);
  const shares = Object.values(release.numbers).map((n) => n.share);
  const allMoved = shares.length > 0 && shares.every((s) => s === 100);

  return (
    <section>
      <h2>{TITLES[release.status](release)}</h2>
      {open && (
        <div className="card stack">
          <p className="note">Changed: {release.changes.map((c) => settingName(c.setting)).join(", ")}.</p>
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Measure</th><th className="num">Version {release.old_version}</th><th className="num">Version {release.new_version}</th><th className="num">Goal</th><th>Result</th></tr>
              </thead>
              <tbody>
                {release.comparison.map((row) => (
                  <tr key={row.measure}>
                    <td>{row.label}</td>
                    <td className="num">{measure(row.measure, row.old)}</td>
                    <td className="num">{measure(row.measure, row.new)}</td>
                    <td className="num">{measure(row.measure, row.target)}</td>
                    <td className={row.new == null ? "note" : row.ok ? "good" : "bad"}>{row.new == null ? "No data" : row.ok ? "Passes" : "Worse"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {release.status === "testing" && <Approve release={release} path={path} busy={busy} act={act} />}
          {release.status !== "testing" && <p>Approved by {release.approved_by}.</p>}
          {release.status !== "testing" && numbers.length === 0 && <p>No phone number uses this agent, so there are no calls to move.</p>}
          {release.status !== "testing" && numbers.map((number) => <Share key={number} number={number} now={release.numbers[number]?.share ?? 0} path={path} busy={busy} act={act} />)}
          <div className="row">
            {release.status === "live" && <button disabled={busy} onClick={() => act(`${path}/return`)}>Return all calls to version {release.old_version}</button>}
            {allMoved && <button className="quiet" disabled={busy} onClick={() => act(`${path}/close`)}>Finish</button>}
            {release.status !== "live" && <button className="quiet" disabled={busy} onClick={() => act(`${path}/close`)}>Delete this version</button>}
          </div>
        </div>
      )}
    </section>
  );
}

function Approve({ release, path, busy, act }: { release: Release; path: string; busy: boolean; act: Act }) {
  const { me } = useMe();
  const [confirmed, setConfirmed] = useState(false);
  if (release.blockers.length) {
    return (
      <div>
        <strong>Before you can approve</strong>
        <ul>{release.blockers.map((b) => <li key={b}>{b}</li>)}</ul>
        <p className="note">Make test calls to both versions in Retell, then get recent calls here.</p>
      </div>
    );
  }
  if (!me.owner) return <p>An owner of this business can now approve version {release.new_version}.</p>;
  return (
    <form className="stack" onSubmit={(e) => { e.preventDefault(); void act(`${path}/approve`, { confirmed }); }}>
      <label className="confirm">
        <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} required />
        I listened to version {release.new_version}. It says it is automated, and it offers a route to a person.
      </label>
      <p className="note">This is recorded as approved by {me.name}.</p>
      <div><button disabled={busy}>Approve version {release.new_version}</button></div>
    </form>
  );
}

function Share({ number, now, path, busy, act }: { number: string; now: number; path: string; busy: boolean; act: Act }) {
  const { me } = useMe();
  return (
    <div>
      <p><strong>{number}</strong>: {now}% of calls go to the new version.</p>
      {!me.owner && <p className="note">An owner can change this share.</p>}
      <div className="row">
        {me.owner && [10, 25, 50, 100].map((percent) => (
          <button key={percent} className="quiet" disabled={busy || percent === now} onClick={() => act(`${path}/share`, { number, percent })}>Send {percent}%</button>
        ))}
      </div>
    </div>
  );
}
