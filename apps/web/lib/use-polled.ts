"use client";
import { useCallback, useEffect, useState } from "react";
import { request } from "./calls";

/** Loads a path, and loads it again every two seconds while `waiting` says it is unfinished. */
export function usePolled<T>(path: string, waiting: (data: T) => boolean) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      setData(await request<T>(path));
      setError(null);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }, [path]);

  useEffect(() => void reload(), [reload]);

  const unfinished = data !== null && waiting(data);
  useEffect(() => {
    if (!unfinished) return;
    const timer = setInterval(reload, 2000);
    return () => clearInterval(timer);
  }, [unfinished, reload]);

  return { data, error, reload };
}
