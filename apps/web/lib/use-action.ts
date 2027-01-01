"use client";
import { useState } from "react";
import { request } from "./calls";

/** Sends one change at a time, then runs `after`. Returns whether it worked. */
export function useAction(after: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function act(path: string, body?: unknown, method = "POST"): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    let worked = true;
    try {
      await request(path, {
        method,
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (failure) {
      worked = false;
      setProblem((failure as Error).message);
    }
    await after();
    setBusy(false);
    return worked;
  }

  return { act, busy, problem };
}

export type Act = ReturnType<typeof useAction>["act"];
