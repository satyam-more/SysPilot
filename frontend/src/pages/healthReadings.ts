import type { SystemHealth } from "../api/client";

export const MAX_READINGS = 12;
export const INTERVAL_MS = 5000;

export type Reading = {
  cpu: number;
  memory: number;
  disk: number;
  cores: number | null;
  availableGiB: number;
  freeGiB: number;
  uptimeHours: number;
  time: string;
};

// Keep only the values shown in the UI. The full API response can include mount paths.
export function toReading(data: SystemHealth): Reading {
  const cpu = data.cpu?.percent;
  const memory = data.memory?.percent;
  const disk = data.disk?.percent;
  const available = data.memory?.available_mb;
  const free = data.disk?.free_gb;
  const uptime = data.uptime_hours;
  if (
    ![cpu, memory, disk].every((n) => Number.isFinite(n) && n >= 0 && n <= 100) ||
    ![available, free, uptime].every((n) => Number.isFinite(n) && n >= 0)
  ) {
    throw new Error("Invalid health reading");
  }
  const cores = data.cpu.cores;
  return {
    cpu, memory, disk,
    cores: cores !== null && Number.isSafeInteger(cores) && cores > 0 ? cores : null,
    availableGiB: available / 1024,
    freeGiB: free,
    uptimeHours: uptime,
    time: new Date().toLocaleTimeString(),
  };
}

export function guidance(history: Reading[]) {
  const latest = history[history.length - 1];
  const notes: string[] = [];
  if (latest.disk >= 90) {
    notes.push("Root disk usage is high. Review large downloads and your trash before freeing space.");
  }
  if (latest.memory >= 85) {
    notes.push("Memory use is high. Save your work, close unused tabs and check again.");
  }
  if (latest.cpu >= 85) {
    const sustained = history.length >= 3 && history.slice(-3).every((r) => r.cpu >= 85);
    notes.push(sustained
      ? "CPU use was high for three checks. Sort by CPU in System Monitor to see which apps are busy."
      : "CPU use is high on this check. Check again after a few seconds to see if it settles.");
  }
  return notes;
}

export function usageRange(values: number[]) {
  const low = Math.min(...values);
  const high = Math.max(...values);
  return low === high ? `Steady at ${high}%` : `Range ${low}–${high}%`;
}

// Deliberately exclude absolute timestamps, hardware identifiers and environment details.
export function makeReport(history: Reading[]) {
  const latest = history[history.length - 1];
  const lines = ["SysPilot | Local health summary",
    history.length === 1 ? "1 reading" : `${history.length} readings, oldest to newest`, ""];
  for (const [key, name] of [["cpu", "CPU"], ["memory", "Memory"], ["disk", "Root disk"]] as const) {
    const values = history.map((r) => r[key]);
    lines.push(`${name} usage (latest): ${latest[key]}%`);
    if (values.length > 1) lines.push(`  Samples (%): ${values.join(", ")}`);
  }
  return lines.join("\n");
}
