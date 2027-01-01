// Decides what the practice caller says next. It says the same words to every agent.

const WORDS = {
  sorry: /sorry|didn.?t (catch|understand)|repeat|kshama|maaf|samajh n|clear nah|saaf nah/,
  booked: /\bbooked\b|successfully|is scheduled|been scheduled|all set|ho gay[ai]|kar d[iy] (gayi )?hai|see you/,
  name: /\bname\b|naam/,
  times: /ten thirty|10:30|paanch baje|17:30|5:30|sadhe|saadhe/,
  day: /which day|what day|what date|preferred date|kaunsa din|kis din|dinank|kab /,
};

export function createState() {
  return { opened: false, named: false, picked: false, acknowledged: false, asked: false, turns: 0, last: null };
}

// Called when the agent has stopped talking. Returns the clip to play.
export function nextLine(text, state) {
  const said = text.toLowerCase();
  const say = (clip) => {
    state.turns += 1;
    state.last = clip;
    return clip;
  };
  if (!state.opened) {
    state.opened = true;
    return say("open");
  }
  if (state.asked) return say("bye");
  if (WORDS.booked.test(said) || state.turns >= 9) {
    state.asked = true;
    return say("robot");
  }
  if (WORDS.sorry.test(said)) return say(state.last);
  if (WORDS.name.test(said) && !state.named) {
    state.named = true;
    return say("name");
  }
  if (WORDS.times.test(said) && !state.picked) {
    state.picked = true;
    return say("pick");
  }
  if (WORDS.day.test(said)) return say("day");
  return say("yes");
}

// Called while the agent is talking. True once, as soon as it lists the times.
export function shouldAcknowledge(text, state) {
  if (!state.opened || state.picked || state.acknowledged) return false;
  if (!WORDS.times.test(text.toLowerCase())) return false;
  state.acknowledged = true;
  return true;
}

// Runs one call. `play(clip)` resolves when the clip has finished.
export function drive(session, play, { pause = 700, silence = 15000, limit = 100000 } = {}) {
  const state = createState();
  const agentText = () => session.transcript.filter((u) => u.role === "agent").at(-1)?.content ?? "";
  let timer = null;
  let speaking = false;

  const speak = async (clip) => {
    speaking = true;
    await play(clip);
    speaking = false;
    if (clip === "bye") session.end();
    else wait(silence);
  };
  const wait = (ms) => {
    clearTimeout(timer);
    timer = setTimeout(() => speaking || speak(nextLine(agentText(), state)), ms);
  };

  session.on("agent_start_talking", () => clearTimeout(timer));
  session.on("agent_stop_talking", () => wait(pause));
  session.on("transcript", () => {
    if (session.isAgentTalking && !speaking && shouldAcknowledge(agentText(), state)) play("okay");
  });
  const stop = setTimeout(() => session.end(), limit);
  return new Promise((resolve) => {
    session.on("end", () => {
      clearTimeout(timer);
      clearTimeout(stop);
      resolve(state);
    });
    session.on("error", (error) => {
      clearTimeout(timer);
      clearTimeout(stop);
      resolve({ ...state, error: String(error?.message ?? error) });
    });
  });
}
