import { clock, evidence, kindTitle, type Finding, type Turn } from "@/lib/calls";

type Props = { turns: Turn[]; findings: Finding[]; now: number; onPick: (start: number) => void };

/** Who spoke when, with the robotic moments underneath. The lists below it hold the same facts. */
export function Timeline({ turns, findings, now, onPick }: Props) {
  const length = Math.max(1, ...turns.map((t) => t.end));
  const place = (start: number, end: number) => ({
    left: `${(start / length) * 100}%`,
    width: `${((end - start) / length) * 100}%`,
  });
  const lane = (speaker: Turn["speaker"]) =>
    turns
      .filter((t) => t.speaker === speaker)
      .map((t) => (
        <i key={t.start} className={speaker} style={place(t.start, t.end)} title={`${clock(t.start)} ${t.text}`} onClick={() => onPick(t.start)} />
      ));
  return (
    <div className="timeline" aria-hidden="true">
      <span>Caller</span><div className="lane">{lane("caller")}</div>
      <span>Agent</span><div className="lane">{lane("agent")}</div>
      <span>To fix</span>
      <div className="lane">
        {findings.map((f, i) => (
          <i key={i} className="finding" style={place(f.start, f.end)} title={`${clock(f.start)} ${kindTitle(f.kind)}: ${evidence(f)}`} onClick={() => onPick(f.start)} />
        ))}
      </div>
      <span />
      <div className="scale"><b>0:00</b><b>{clock(length)}</b></div>
      <div className="track"><i className="now" style={{ left: `${Math.min(1, now / length) * 100}%` }} /></div>
    </div>
  );
}
