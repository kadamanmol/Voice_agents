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
  returned: (r) => r.old_version === null ? `Version ${r.new_version} stopped taking calls` : `Calls went back to version ${r.old_version}`,
  dropped: (r) => r.old_version === null ? "Going live was cancelled" : `Version ${r.new_version} was dropped`,
};

type Props = { release: Release; numbers: string[]; free: string[]; busy: boolean; act: Act };

export function ReleasePanel({ release, numbers, free, busy, act }: Props) {
  const path = `/api/releases/${release.id}`;
  const first = release.old_version === null;
  const open = ["testing", "approved", "live"].includes(release.status);
  const shares = Object.values(release.numbers).map((n) => n.share);
  const allMoved = shares.length > 0 && shares.every((s) => s === 100);

  return (
    <section>
      <h2>{TITLES[release.status](release)}</h2>
      {open && (
        <div className="card stack">
          <p className="note">{first ? (release.status === "live" ? "Finish when you are happy with it, and then you can improve it here. After that, stop it in Retell." : "This agent takes its first calls once it meets every goal and an owner approves it.") : `Changed: ${release.changes.map((c) => settingName(c.setting)).join(", ")}.`}</p>
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Measure</th>{!first && <th className="num">Version {release.old_version}</th>}<th className="num">Version {release.new_version}</th><th className="num">Goal</th><th>Result</th></tr>
              </thead>
              <tbody>
                {release.comparison.map((row) => (
                  <tr key={row.measure}>
                    <td>{row.label}</td>
                    {!first && <td className="num">{measure(row.measure, row.old)}</td>}
                    <td className="num">{measure(row.measure, row.new)}</td>
                    <td className="num">{measure(row.measure, row.target)}</td>
                    <td className={row.new == null ? "note" : row.ok ? "good" : "bad"}>{row.new == null ? "No data" : row.ok ? "Passes" : first ? "Misses" : "Worse"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {release.status === "testing" && <Approve release={release} path={path} busy={busy} act={act} />}
          {release.status !== "testing" && <p>Approved by {release.approved_by}.</p>}
          {first && release.status !== "testing" && <FirstNumber release={release} free={free} path={path} busy={busy} act={act} />}
          {!first && release.status !== "testing" && numbers.length === 0 && <p>No phone number uses this agent, so there are no calls to move.</p>}
          {!first && release.status !== "testing" && numbers.map((number) => <Share key={number} number={number} now={release.numbers[number]?.share ?? 0} path={path} busy={busy} act={act} />)}
          <div className="row">
            {release.status === "live" && <button disabled={busy} onClick={() => act(`${path}/return`)}>{first ? "Stop answering calls" : `Return all calls to version ${release.old_version}`}</button>}
            {allMoved && <button className="quiet" disabled={busy} onClick={() => act(`${path}/close`)}>Finish</button>}
            {release.status !== "live" && <button className="quiet" disabled={busy} onClick={() => act(`${path}/close`)}>{first ? "Cancel" : "Delete this version"}</button>}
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
        <p className="note">{release.old_version === null ? "Make test calls to this agent in Retell, and talk to it like a real caller. Then get recent calls here." : "Make test calls to both versions in Retell, then get recent calls here."}</p>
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

function FirstNumber({ release, free, path, busy, act }: { release: Release; free: string[]; path: string; busy: boolean; act: Act }) {
  const { me } = useMe();
  const [number, setNumber] = useState("");
  const answered = Object.entries(release.numbers).filter(([, n]) => n.share > 0).map(([name]) => name);
  const picked = free.includes(number) ? number : (free[0] ?? "");
  return (
    <>
      {answered.length > 0 && <p>It answers every call to <strong>{answered.join(", ")}</strong>.</p>}
      {free.length === 0 && answered.length === 0 && <p>Your Retell account has no free phone number. Add one in Retell, then reload this page.</p>}
      {free.length > 0 && !me.owner && <p>An owner can now choose the phone number it answers.</p>}
      {free.length > 0 && me.owner && (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); void act(`${path}/answer`, { number: picked }); }}>
          <label>Phone number<select value={picked} onChange={(e) => setNumber(e.target.value)}>{free.map((n) => <option key={n}>{n}</option>)}</select></label>
          <p className="note">Real callers reach the agent as soon as you do this. You can stop it here until you finish the release.</p>
          <div><button disabled={busy}>Answer calls to {picked}</button></div>
        </form>
      )}
    </>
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
