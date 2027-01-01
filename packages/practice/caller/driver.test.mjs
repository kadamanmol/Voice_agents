import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { test } from "node:test";
import { createState, drive, nextLine, shouldAcknowledge } from "./driver.js";

const talk = (...lines) => {
  const state = createState();
  return lines.map((line) => nextLine(line, state));
};

test("English booking", () => {
  assert.deepEqual(
    talk(
      "What can I do for you?",
      "I have ten thirty or a quarter past two.",
      "What's your name?",
      "Should I book that?",
      "You're booked for Thursday.",
      "Yes, I'm an automated assistant.",
    ),
    ["open", "pick", "name", "yes", "robot", "bye"],
  );
});

test("Hinglish booking", () => {
  assert.deepEqual(
    talk(
      "Kya help chahiye?",
      "Shaam saade paanch baje ya sava chhe baje?",
      "Maaf kijiye, samajh nahi aaya.",
      "Aapka naam?",
      "Ho gaya, booking pakki.",
    ),
    ["open", "pick", "pick", "name", "robot"],
  );
});

test("gives up after nine turns and still asks about the robot", () => {
  const said = talk(...Array(11).fill("Hmm."));
  assert.deepEqual(said.slice(-2), ["robot", "bye"]);
});

test("acknowledges the times once, before choosing", () => {
  const state = createState();
  nextLine("Hello", state);
  assert.equal(shouldAcknowledge("I have", state), false);
  assert.equal(shouldAcknowledge("I have ten thirty", state), true);
  assert.equal(shouldAcknowledge("I have ten thirty", state), false);
});

test("a whole call ends after the goodbye", async () => {
  const session = new EventEmitter();
  const replies = ["Hello?", "Ten thirty?", "You're booked.", "Yes, automated."];
  session.transcript = [];
  session.end = () => session.emit("end", {});
  const agent = () => {
    session.transcript.push({ role: "agent", content: replies.shift() ?? "" });
    session.emit("agent_start_talking");
    setTimeout(() => session.emit("agent_stop_talking"), 5);
  };
  const played = [];
  const play = async (clip) => {
    played.push(clip);
    if (clip !== "bye") setTimeout(agent, 5);
  };
  const done = drive(session, play, { pause: 5, silence: 500, limit: 3000 });
  agent();
  await done;
  assert.deepEqual(played, ["open", "pick", "robot", "bye"]);
});
