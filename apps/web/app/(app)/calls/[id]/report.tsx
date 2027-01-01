"use client";
import { useRef, useState } from "react";
import { clock, evidence, kindTitle, LIMITS, type CallDetail } from "@/lib/calls";
import { Timeline } from "./timeline";

type Props = { call: CallDetail; report: NonNullable<CallDetail["report"]> };

export function Report({ call, report }: Props) {
  const { metrics, findings, turns } = report;
  const player = useRef<HTMLAudioElement>(null);
  const [now, setNow] = useState(0);

  // Start a little early, so the moment is heard in context.
  function listen(start: number) {
    if (!player.current) return;
    player.current.currentTime = Math.max(0, start - 1.5);
    void player.current.play();
  }

  const seconds = (value: number | null) => (value == null ? "–" : `${value.toFixed(1)} s`);
  const over = (value: number | null, limit: number) => value != null && value > limit;
  const tiles = [
    { label: "Usual reply", value: seconds(metrics.reply_delay_median), goal: `${LIMITS.middleReply} s or less`, bad: over(metrics.reply_delay_median, LIMITS.middleReply) },
    { label: "Slowest replies", value: seconds(metrics.reply_delay_p95), goal: `${LIMITS.slowReply} s or less`, bad: over(metrics.reply_delay_p95, LIMITS.slowReply) },
    { label: "Talked over the caller", value: String(metrics.caller_cut_offs), goal: "0", bad: metrics.caller_cut_offs > 0 },
    { label: "Longest sentence", value: metrics.longest_sentence_words == null ? "–" : `${metrics.longest_sentence_words} words`, goal: `${LIMITS.sentenceWords} words or fewer`, bad: over(metrics.longest_sentence_words, LIMITS.sentenceWords) },
  ];

  const answers = Object.entries(report.answers ?? {});

  return (
    <>
      {answers.length > 0 && (
        <section className="card">
          <h2 className="first">What the caller wanted</h2>
          <dl className="answers">{answers.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
          <p className="note">Worked out by Retell, so check it against the recording.</p>
        </section>
      )}
      <p className="lead">
        {findings.length === 0
          ? "We found no robotic moments in the timing or wording. This does not judge the voice itself."
          : `${findings.length} ${findings.length === 1 ? "moment gives" : "moments give"} this agent away.`}
      </p>
      {call.language === "hi" && <p className="note">Only timing is scored for Hindi and Hinglish. The transcript has many mistakes.</p>}
      <dl className="tiles">
        {tiles.map((tile) => (
          <div key={tile.label} className="card">
            <dt>{tile.label}</dt>
            <dd className="value">{tile.value}</dd>
            <dd className={tile.bad ? "bad" : "note"}>{tile.bad ? "Misses the goal: " : "Goal: "}{tile.goal}</dd>
          </div>
        ))}
      </dl>
      <section className="card player">
        <audio ref={player} controls preload="metadata" src={`/api/calls/${call.id}/audio`} onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} />
        <Timeline turns={turns} findings={findings} now={now} onPick={listen} />
      </section>
      {findings.length > 0 && (
        <>
          <h2>Moments to fix</h2>
          <ol className="moments">
            {findings.map((f, i) => (
              <li key={i}>
                <button className="time" onClick={() => listen(f.start)} aria-label={`Listen at ${clock(f.start)}`}>▶ {clock(f.start)}</button>
                <div><strong>{kindTitle(f.kind)}</strong><br />{evidence(f)}</div>
              </li>
            ))}
          </ol>
        </>
      )}
      <h2>Transcript</h2>
      <p className="note">Written by speech recognition, so some words may be wrong.</p>
      <ol className="moments">
        {turns.map((t, i) => (
          <li key={i} aria-current={now >= t.start && now < t.end ? "true" : undefined}>
            <button className="time" onClick={() => listen(t.start)} aria-label={`Listen at ${clock(t.start)}`}>▶ {clock(t.start)}</button>
            <div><strong>{t.speaker === "agent" ? "Agent" : "Caller"}</strong><br />{t.text}</div>
          </li>
        ))}
      </ol>
    </>
  );
}
