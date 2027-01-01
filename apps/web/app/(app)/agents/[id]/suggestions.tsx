"use client";
import { useState } from "react";
import { settingName, type Agent } from "@/lib/agents";
import type { Act } from "@/lib/use-action";

export function Suggestions({ agent, busy, act }: { agent: Agent; busy: boolean; act: Act }) {
  const [off, setOff] = useState<Record<string, boolean>>({});
  const [texts, setTexts] = useState<Record<string, string>>({});
  const picked = agent.suggestions.filter((c) => !off[c.id]);
  const scored = agent.versions.find((v) => v.version === agent.version)?.scored;

  const create = () =>
    void act(`/api/agents/${agent.id}/versions`, { changes: picked.map((c) => ({ id: c.id, text: texts[c.id] })) });

  return (
    <>
      <h2>Suggested changes</h2>
      {!agent.script_editable && <p className="note">This agent uses a conversation flow. We can suggest timing changes, but not script changes.</p>}
      {agent.suggestions.length === 0 && (
        <p className="note">{scored ? "The scores give us nothing to change." : `We need scored calls of version ${agent.version} first.`}</p>
      )}
      {agent.suggestions.length > 0 && (
        <div className="changes">
          <p className="note">Based on {scored} scored {scored === 1 ? "call" : "calls"} of version {agent.version}.</p>
          {agent.suggestions.map((c) => (
            <div key={c.id} className="card change">
              <input id={c.id} type="checkbox" checked={!off[c.id]} onChange={(e) => setOff({ ...off, [c.id]: !e.target.checked })} />
              <div>
                <label htmlFor={c.id}><strong>{settingName(c.setting)}</strong></label>
                <p>{c.why}</p>
                {typeof c.after === "number" ? (
                  <p className="value">From {c.before} to {c.after}, on Retell&apos;s scale of 0 to 1.</p>
                ) : (
                  <>
                    {c.action === "set" && <p className="note">Now: “{c.before}”</p>}
                    <textarea rows={c.action === "add" ? 5 : 3} aria-label={`New text: ${settingName(c.setting)}`} value={texts[c.id] ?? c.after} onChange={(e) => setTexts({ ...texts, [c.id]: e.target.value })} />
                  </>
                )}
              </div>
            </div>
          ))}
          <p className="note">This makes a new version in Retell for testing. Your phone numbers keep the current version. If your own software starts calls without naming a version, set a fixed version there first.</p>
          <div><button disabled={busy || picked.length === 0} onClick={create}>Create test version</button></div>
        </div>
      )}
    </>
  );
}
