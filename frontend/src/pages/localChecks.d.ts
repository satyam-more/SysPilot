export type Check = "ram" | "ram-names" | "graphics" | "warnings";
export interface Evidence { kind: Check; rows: string[] }
export function mountChecks(host: HTMLElement,
  request: (kind: Check, signal: AbortSignal) => Promise<Evidence>): () => void;
