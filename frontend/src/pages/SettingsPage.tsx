import { useState, useEffect, useCallback } from "react";
import { modelAPI } from "../api/client";
import type { ModelStatus } from "../api/client";

// Models available per provider.
const PROVIDER_MODELS: Record<string, string[]> = {
  groq: ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
  openai: ["gpt-4o-mini", "gpt-4o", "gpt-4-turbo"],
};

export default function SettingsPage() {
  const [status, setStatus] = useState<ModelStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStatus = useCallback(async () => {
    try {
      const resp = await modelAPI.getStatus();
      setStatus(resp.data);
      setError(null);
    } catch {
      setError("Could not reach backend. Is it running on port 8000?");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStatus();
  }, [fetchStatus]);

  if (loading) {
    return <div className="card"><p>Loading settings...</p></div>;
  }

  return (
    <>
      {error && <div className="notice error">{error}</div>}
      <ModelModeSection status={status} onUpdate={fetchStatus} />
      <ApiKeySection status={status} onUpdate={fetchStatus} />
    </>
  );
}

// ---------------------------------------------------------------------------
// Model Mode
// ---------------------------------------------------------------------------

function ModelModeSection({
  status,
}: {
  status: ModelStatus | null;
  onUpdate: () => void;
}) {
  const connected = status?.key_configured ?? false;

  return (
    <div className="card">
      <h2>AI Model</h2>
      <p style={{ marginBottom: 14, color: "var(--text-muted)" }}>
        System snapshots run locally without a key. For chat, connect Groq or
        OpenAI. The provider can receive your questions, recent conversation
        and diagnostic results. Provider fees may apply.
      </p>

      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span className={`status-badge ${connected ? "online" : "offline"}`}>
          <span className="status-dot" />
          {connected ? "Ready" : "No cloud key"}
        </span>
        {status?.model && connected && (
          <span style={{ color: "var(--text-muted)", fontSize: 13 }}>
            Model: {status.model}
          </span>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// API Key
// ---------------------------------------------------------------------------

function ApiKeySection({
  status,
  onUpdate,
}: {
  status: ModelStatus | null;
  onUpdate: () => void;
}) {
  const [provider, setProvider] = useState("groq");
  const [model, setModel] = useState<string>(PROVIDER_MODELS.groq[0]);
  const [key, setKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "warning" | "error"; text: string } | null>(null);

  const keyConfigured = status?.key_configured ?? false;
  const keyPersistent = status?.key_persistent ?? false;

  const saveKey = async () => {
    if (!key.trim()) return;
    setSaving(true);
    setMessage(null);
    try {
      const resp = await modelAPI.saveApiKey(provider, model, key);
      setKey("");
      setMessage({ type: "success", text: `Key saved (${resp.data.masked_key}). Testing connection…` });
      await onUpdate();
      try {
        const test = await modelAPI.testConnection();
        setMessage(
          test.data.success
            ? { type: "success", text: `Connected to ${test.data.model}. API mode is active.` }
            : { type: "error", text: test.data.error ?? "Key saved but connection test failed." }
        );
      } catch {
        /* status refresh already done */
      }
    } catch (err: any) {
      setMessage({ type: "error", text: err.response?.data?.detail ?? "Failed to save key." });
    } finally {
      setSaving(false);
    }
  };

  const deleteKey = async () => {
    setSaving(true);
    setMessage(null);
    try {
      await modelAPI.deleteApiKey();
      setMessage({ type: "success", text: "API key removed." });
      await onUpdate();
    } catch {
      setMessage({ type: "error", text: "Failed to delete key." });
    } finally {
      setSaving(false);
    }
  };

  const testConnection = async () => {
    setTesting(true);
    setMessage(null);
    try {
      const resp = await modelAPI.testConnection();
      setMessage(
        resp.data.success
          ? { type: "success", text: `Connection successful — model: ${resp.data.model}` }
          : { type: "error", text: resp.data.error ?? "Connection failed." }
      );
    } catch (err: any) {
      setMessage({ type: "error", text: err.response?.data?.detail ?? "Could not test connection." });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="card">
      <h2>API Key</h2>

      {keyConfigured && !keyPersistent && (
        <div className="notice warning">
          API key is stored in memory only and will be lost on restart (OS
          keyring unavailable).
        </div>
      )}

      {message && <div className={`notice ${message.type}`}>{message.text}</div>}

      {keyConfigured ? (
        <>
          <p style={{ marginBottom: 12, color: "var(--text-muted)" }}>
            An API key is configured.
          </p>
          <div className="form-actions">
            <button className="btn-secondary" disabled={testing} onClick={testConnection}>
              {testing ? "Testing..." : "Test Connection"}
            </button>
            <button className="btn-danger" disabled={saving} onClick={deleteKey}>
              Remove Key
            </button>
          </div>
        </>
      ) : (
        <>
          <div className="form-row">
            <label htmlFor="model-provider">Provider</label>
            <select id="model-provider"
              value={provider}
              onChange={(e) => {
                const p = e.target.value;
                setProvider(p);
                setModel(PROVIDER_MODELS[p][0]);
              }}
            >
              <option value="groq">Groq</option>
              <option value="openai">OpenAI</option>
            </select>
          </div>
          <div className="form-row">
            <label htmlFor="chat-model">Model</label>
            <select id="chat-model" value={model} onChange={(e) => setModel(e.target.value)}>
              {PROVIDER_MODELS[provider].map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>
          <div className="form-row">
            <label htmlFor="provider-api-key">API Key</label>
            <input id="provider-api-key"
              autoComplete="off"
              type="password"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder={provider === "groq" ? "gsk_..." : "sk-..."}
            />
          </div>
          <p className="key-disclosure">Saving a key sends a connection test to the selected provider.</p>
          <div className="form-actions">
            <button className="btn-primary" disabled={saving || !key.trim()} onClick={saveKey}>
              {saving ? "Saving..." : "Save Key"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
