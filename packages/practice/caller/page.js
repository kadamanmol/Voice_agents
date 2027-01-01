// Runs test calls in a browser. Plays recorded caller lines, so the microphone is never used.
import { RetellClient } from "retell-client-js-sdk";
import { drive } from "./driver.js";

const { calls, clips } = JSON.parse(document.getElementById("data").textContent);
const AT_ONCE = 2;

const audio = new AudioContext();
const list = document.getElementById("calls");
const form = document.getElementById("form");
const button = document.getElementById("start");
const summary = document.getElementById("summary");

const rows = calls.map((_, i) => {
  const row = list.appendChild(document.createElement("li"));
  row.textContent = `Call ${i + 1}: waiting`;
  return row;
});
const show = (i, text) => (rows[i].textContent = `Call ${i + 1}: ${text}`);

// The Retell library asks the browser for a microphone. Give it our recorded voice instead.
let nextStream = null;
navigator.mediaDevices.getUserMedia = async () => nextStream;

let client;
let starting = Promise.resolve();
function start(call) {
  const opened = starting.then(async () => {
    const line = audio.createMediaStreamDestination();
    nextStream = line.stream;
    const session = client.createWebCall({
      agent_id: call.agent_id,
      agent_version: "latest",
      metadata: { source: "practice" },
    });
    const seen = {};
    session.on("error", (error) => (seen.error = String(error?.message ?? error)));
    await Promise.race([session.ready.catch(() => {}), new Promise((r) => setTimeout(r, 10000))]);
    return { session, line, seen };
  });
  starting = opened.catch(() => {});
  return opened;
}

async function decode(name) {
  const bytes = Uint8Array.from(atob(clips[name]), (c) => c.charCodeAt(0));
  return audio.decodeAudioData(bytes.buffer);
}

async function run(i, voices) {
  show(i, "talking");
  try {
    const { session, line, seen } = await start(calls[i]);
    const play = (clip) =>
      new Promise((resolve) => {
        const source = audio.createBufferSource();
        source.buffer = voices[`${calls[i].language}-${clip}`];
        source.connect(line);
        source.onended = resolve;
        source.start();
      });
    const result = session.status === "ended" ? { error: `could not connect (${seen.error ?? "no reason given"})` } : await drive(session, play);
    show(i, result.error ? `problem: ${result.error}` : "done");
    return !result.error;
  } catch (error) {
    show(i, `problem: ${error.message}`);
    return false;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const key = document.getElementById("key").value.trim();
  if (!key.startsWith("public_key_")) {
    summary.textContent = "That is not a public key. A Retell public key starts with public_key_.";
    return;
  }
  button.disabled = true;
  summary.textContent = "";
  client = new RetellClient({ key });
  await audio.resume();
  const voices = Object.fromEntries(
    await Promise.all(Object.keys(clips).map(async (name) => [name, await decode(name)])),
  );
  // One call first. If it fails, stop instead of repeating the same problem.
  if (!(await run(0, voices))) {
    summary.textContent = "The first call did not work, so the rest were not started. Tell Claude what the list says.";
    button.disabled = false;
    return;
  }
  let next = 1;
  let good = 1;
  const worker = async () => {
    while (next < calls.length) if (await run(next++, voices)) good += 1;
  };
  await Promise.all(Array.from({ length: AT_ONCE }, worker));
  summary.textContent = `Finished. ${good} of ${calls.length} calls worked. Tell Claude "done".`;
});
