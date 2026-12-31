// Sends a crash report, once per error and page load, and hears of the errors no page shows (in a tap, in the background).
import { useCallback, useEffect } from "react";

import { useApi } from "../api/context";
import { describeCrash, isLostConnection, readCrashChoice } from "../lib/crashes";

const told = new Set<string>();

/** Sends what is told of an error if the person allows it. It never fails: a report that cannot be sent is dropped. */
export function useSendCrash(): (error: unknown) => Promise<void> {
  const api = useApi();
  return useCallback(
    async (error) => {
      if (readCrashChoice() !== "on") return;
      const report = describeCrash(error);
      if (report === null) return;
      const key = `${report.error} ${String(report.places[0])}`;
      if (told.has(key)) return;
      told.add(key);
      try {
        await api.POST("/api/crashes", { body: report });
      } catch {
        // No connection: the next one is told.
      }
    },
    [api],
  );
}

export function CrashWatch() {
  const send = useSendCrash();
  useEffect(() => {
    const failed = (event: ErrorEvent) => void send(event.error);
    const refused = (event: PromiseRejectionEvent) => {
      if (!isLostConnection(event.reason)) void send(event.reason);
    };
    window.addEventListener("error", failed);
    window.addEventListener("unhandledrejection", refused);
    return () => {
      window.removeEventListener("error", failed);
      window.removeEventListener("unhandledrejection", refused);
    };
  }, [send]);
  return null;
}
