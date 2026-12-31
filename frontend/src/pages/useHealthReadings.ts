import { useCallback, useEffect, useRef, useState } from "react";
import { sysAPI } from "../api/client";
import { INTERVAL_MS, MAX_READINGS, toReading, type Reading } from "./healthReadings";

export function useHealthReadings() {
  const [history, setHistory] = useState<Reading[]>([]);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [watching, setWatching] = useState(false);
  const [notice, setNotice] = useState("");
  const pending = useRef<AbortController | null>(null);

  const cancelRead = useCallback(() => {
    pending.current?.abort();
    pending.current = null;
  }, []);

  const stop = useCallback((message: string) => {
    cancelRead();
    setBusy(false);
    setWatching(false);
    setNotice(message);
  }, [cancelRead]);

  const read = useCallback(async (fresh = false) => {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setFailed(false);
    try {
      const { data } = await sysAPI.health(controller.signal);
      if (controller.signal.aborted) return;
      const next = toReading(data);
      setHistory((prev) => fresh ? [next] : [...prev, next].slice(-MAX_READINGS));
    } catch {
      if (controller.signal.aborted) return;
      setFailed(true);
      setWatching(false);
      setNotice("");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
  }, []);

  useEffect(() => cancelRead, [cancelRead]);

  useEffect(() => {
    if (!watching) return;
    // Skip a tick when the previous request is still running. Never queue reads.
    const onVisibility = () => {
      if (document.hidden) stop("Watch stopped while the window was hidden.");
    };
    if (document.hidden) {
      onVisibility();
      return;
    }
    void read(true);
    const duration = INTERVAL_MS * MAX_READINGS;
    const end = performance.now() + duration;
    const deadline = window.setTimeout(() => stop("One-minute watch complete."), duration);
    const timer = window.setInterval(() => {
      if (performance.now() < end && !document.hidden) void read();
    }, INTERVAL_MS);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(deadline);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [watching, read, stop]);

  function clear() {
    stop("");
    setHistory([]);
    setFailed(false);
  }

  return {
    history, busy, watching, failed, notice, clear,
    refresh() { setNotice(""); void read(); },
    startWatch() { setNotice(""); setWatching(true); },
    stopWatch() { stop("Watch stopped."); },
  };
}
