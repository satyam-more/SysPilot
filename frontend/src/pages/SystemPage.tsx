import { useState, useRef, useEffect } from "react";
import HealthSnapshot, { Pulse } from "./HealthSnapshot";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { sysAPI } from "../api/client";
import type { PendingAction } from "../api/client";

interface Turn {
  id: number;
  question: string;
  answer: string | null;
  tools: string[];
  pending: PendingAction | null;
  error: string | null;
  loading: boolean;
}

interface Session {
  id: string;
  title: string;
  createdAt: number;
  turns: Turn[];
}

const SESSIONS_KEY = "syspilot:sessions";
const ACTIVE_KEY = "syspilot:active-session";

const newId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

function makeSession(): Session {
  return { id: newId(), title: "New chat", createdAt: Date.now(), turns: [] };
}

// Load saved sessions from localStorage. Transient per-turn fields (loading,
// pending actions) aren't meaningful across reloads, so reset them.
function loadSessions(): Session[] {
  try {
    const raw = localStorage.getItem(SESSIONS_KEY);
    if (!raw) return [];
    const saved = JSON.parse(raw) as Session[];
    if (!Array.isArray(saved)) return [];
    return saved.map((s) => ({
      ...s,
      turns: (s.turns ?? []).map((t) => ({ ...t, loading: false, pending: null })),
    }));
  } catch {
    return [];
  }
}

export default function SystemPage({ onOpenSettings }: { onOpenSettings?: () => void }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  // --- Multi-session (ChatGPT-style) state ---------------------------------
  const [sessions, setSessions] = useState<Session[]>(() => {
    const loaded = loadSessions();
    return loaded.length ? loaded : [makeSession()];
  });
  const [activeId, setActiveId] = useState<string>(() => {
    try {
      const saved = localStorage.getItem(ACTIVE_KEY);
      if (saved && sessions.some((s) => s.id === saved)) return saved;
    } catch {
      // An isolated browser may disable persistent storage.
    }
    return sessions[0].id;
  });

  // Ensure activeId always points at an existing session.
  const active = sessions.find((s) => s.id === activeId) ?? sessions[0];
  const turns = active?.turns ?? [];

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  // Persist sessions + active selection so chats survive reloads/restarts.
  useEffect(() => {
    try {
      localStorage.setItem(SESSIONS_KEY, JSON.stringify(sessions));
    } catch {
      /* storage full or unavailable — non-fatal */
    }
  }, [sessions]);

  useEffect(() => {
    try {
      if (activeId) localStorage.setItem(ACTIVE_KEY, activeId);
    } catch {
      // Chat still works in memory when storage is unavailable.
    }
  }, [activeId]);

  // Patch the turns of the active session.
  const setTurns = (updater: (prev: Turn[]) => Turn[]) =>
    setSessions((prev) =>
      prev.map((s) => (s.id === active.id ? { ...s, turns: updater(s.turns) } : s))
    );

  const update = (id: number, patch: Partial<Turn>) =>
    setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, ...patch } : t)));

  // --- Session management ---------------------------------------------------
  const newChat = () => {
    // Reuse an existing empty session if the current one is already blank.
    const empty = sessions.find((s) => s.turns.length === 0);
    if (empty) {
      setActiveId(empty.id);
    } else {
      const s = makeSession();
      setSessions((prev) => [s, ...prev]);
      setActiveId(s.id);
    }
    setQuestion("");
  };

  const selectChat = (id: string) => {
    if (busy) return;
    setActiveId(id);
  };

  const deleteChat = (id: string) => {
    setSessions((prev) => {
      const remaining = prev.filter((s) => s.id !== id);
      const next = remaining.length ? remaining : [makeSession()];
      if (id === activeId) setActiveId(next[0].id);
      return next;
    });
  };

  const submit = async (text = question) => {
    const q = text.trim();
    if (!q || busy) return;
    const id = Date.now();
    const isFirst = turns.length === 0;
    setTurns((p) => [...p, { id, question: q, answer: null, tools: [], pending: null, error: null, loading: true }]);
    // Title the chat from its first question (ChatGPT-style).
    if (isFirst) {
      const title = q.length > 40 ? q.slice(0, 40).trimEnd() + "…" : q;
      setSessions((prev) => prev.map((s) => (s.id === active.id ? { ...s, title } : s)));
    }
    setQuestion("");
    setBusy(true);
    // Build conversation history from completed turns so the agent has context.
    const history = turns
      .filter((t) => t.answer)
      .slice(-6)
      .flatMap((t) => [
        { role: "user" as const, content: Array.from(t.question).slice(0, 4000).join("") },
        { role: "assistant" as const, content: Array.from(t.answer!).slice(0, 4000).join("") },
      ]);
    try {
      const r = await sysAPI.ask(q, history);
      update(id, {
        answer: r.data.pending_action ? "System actions are disabled. Nothing ran." : r.data.answer,
        tools: r.data.tool_calls.map((t) => t.tool),
        pending: r.data.pending_action,
        loading: false,
      });
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      update(id, { error: typeof detail === "string" ? detail : "Could not send this question. Please try again.", loading: false });
    } finally {
      setBusy(false);
    }
  };

  const cancel = async (turnId: number, pending: PendingAction) => {
    setBusy(true);
    try {
      const response = await sysAPI.cancel(pending.pending_id);
      if (response.data.status !== "revoked") throw new Error();
      update(turnId, { pending: null, error: null });
    } catch {
      update(turnId, { error: "Cancellation could not be verified. Retry below. Actions remain disabled." });
    } finally {
      setBusy(false);
    }
  };

  const SUGGESTIONS = [
    "Is my computer healthy?",
    "What's slowing down my computer?",
    "Which apps can I safely close?",
    "How do I free up space?",
  ];

  return (
    <div className="cgpt-layout">
      <aside className="cgpt-sidebar">
        <div className="pilot-brand"><Pulse/><span>SysPilot</span></div>
        <button className="cgpt-newchat" aria-label="New chat" onClick={newChat}>
          <span className="cgpt-plus">+</span><span className="button-name">New chat</span>
        </button>
        <div className="cgpt-session-list">
          {sessions.map((s) => (
            <div
              key={s.id}
              className={`cgpt-session ${s.id === active?.id ? "active" : ""}`}
              onClick={() => selectChat(s.id)}
            >
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><path d="M4 4h16v13H9l-5 4Z"/></svg>
              <span className="cgpt-session-title">{s.title}</span>
              <button
                className="cgpt-session-del"
                title="Delete chat"
                onClick={(e) => { e.stopPropagation(); deleteChat(s.id); }}
              >
                🗑
              </button>
            </div>
          ))}
        </div>
        <div className="cgpt-sidebar-foot">
          <button className="cgpt-settings-btn" aria-label="Settings" onClick={onOpenSettings}>
            <span aria-hidden="true">⚙</span><span className="button-name">Settings</span>
          </button>
        </div>
      </aside>

      <div className="chat">
      {turns.length === 0 ? (
        <div className="welcome">
          <h1>How is your computer running?</h1>
          <p className="intro">Check resource usage locally or ask the assistant a question.</p>
          <HealthSnapshot />
          <h2 className="question-title">Ask the assistant</h2>
          <div className="suggestions">
            {SUGGESTIONS.map((s) => (
              <button key={s} className="suggestion-chip" onClick={() => submit(s)}>
                {s}
              </button>
            ))}
          </div>
          <p className="question-note">Chat uses a configured provider. The snapshot stays on this computer.</p>
        </div>
      ) : (
        <div className="chat-thread">
          {turns.map((turn) => (
            <div key={turn.id} className="chat-turn">
              <div className="msg msg-user">
                <div className="msg-bubble">{turn.question}</div>
                <div className="msg-avatar user">You</div>
              </div>

              <div className="msg msg-assistant">
                <div className="msg-avatar bot"><Pulse /></div>
                <div className="msg-content">
                  {turn.loading && (
                    <div className="msg-bubble bot">
                      <span className="spinner" /> Checking your system…
                    </div>
                  )}
                  {turn.error && <div className="msg-bubble bot error-text">{turn.error}</div>}
                  {turn.answer && (
                    <div className="msg-bubble bot markdown">
                      <Markdown remarkPlugins={[remarkGfm]}>{turn.answer}</Markdown>
                    </div>
                  )}
                  {turn.pending && (
                    <div className="action-card" role="status">
                      Dismiss this legacy request.
                      <button className="btn-secondary" disabled={busy}
                        onClick={() => cancel(turn.id, turn.pending!)}>Cancel</button>
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>
      )}

      <div className="composer">
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
          aria-label="Ask about your computer"
          maxLength={1000}
          placeholder="Ask about your computer…"
          rows={1}
          disabled={busy}
        />
        <button className="composer-send" onClick={() => submit()} disabled={busy || !question.trim()} aria-label="Send">
          {busy ? "…" : "↑"}
        </button>
      </div>
      </div>
    </div>
  );
}
