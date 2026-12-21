import { useEffect, useState } from "react";
import { explainFunction } from "../api";
import type { ChangedFunction, ExplainResponse, HealthResponse } from "../types";

interface ExplainPanelProps {
  fn: ChangedFunction;
  health: HealthResponse | null;
}

export function ExplainPanel({ fn, health }: ExplainPanelProps) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExplainResponse | null>(null);

  useEffect(() => {
    setConfirmOpen(false);
    setError(null);
    setResult(null);
    setElapsed(0);
  }, [fn.id]);

  useEffect(() => {
    if (!loading) return;
    setElapsed(0);
    const id = window.setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, [loading]);

  const llmConfigured = Boolean(health?.llm_configured);

  async function handleConfirmSend(forceRefresh = false) {
    setLoading(true);
    setError(null);
    try {
      const data = await explainFunction(fn.id, forceRefresh);
      setResult(data);
      setConfirmOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach LLM endpoint.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="explain-card">
      <div className="section-head">
        <h3>AI Risk Explanation</h3>
        <div className="btn-group">
          {result && llmConfigured && !confirmOpen && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={loading}
              onClick={() => handleConfirmSend(true)}
            >
              Regenerate
            </button>
          )}
          {!confirmOpen && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading}
              onClick={() => {
                setError(null);
                setConfirmOpen(true);
              }}
            >
              {result ? "Ask again" : "Explain with AI"}
            </button>
          )}
        </div>
      </div>

      {!llmConfigured && !confirmOpen && !result && (
        <p className="muted-note">
          Optional AI explanations are disabled because no LLM key/server is configured in <code>webapp/.env</code>.
          All local analysis works without it.
        </p>
      )}

      {confirmOpen && (
        <div className="consent-box" role="alertdialog" aria-label="Confirm sending code to LLM provider">
          <p>
            <strong>Privacy notice:</strong> Proceeding will send{" "}
            <strong>only this function</strong> (<code>{fn.file}</code>, lines{" "}
            <code>
              {fn.start_line}&ndash;{fn.end_line}
            </code>
            ) and its <strong>direct non-test callers ({Math.min(fn.callers.length, 25)} of {fn.callers.length})</strong>{" "}
            to your configured LLM provider{health?.llm_model ? ` (${health.llm_model})` : ""}. The AI cannot change
            the risk label.
          </p>
          {!llmConfigured && (
            <p className="inline-warn">
              No <code>LLM_API_KEY</code> is configured on the server yet. Set up Ollama or a cloud API key in{" "}
              <code>webapp/.env</code>, then click Refresh.
            </p>
          )}
          {loading && (
            <p className="muted-note">
              Waiting for {health?.llm_model ?? "LLM"} ({elapsed}s elapsed — first local Ollama call may take longer
              while loading the model into memory)…
            </p>
          )}
          <div className="consent-actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading || !llmConfigured}
              onClick={() => handleConfirmSend(false)}
            >
              {loading ? `Thinking… (${elapsed}s)` : "Confirm & send code"}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={loading}
              onClick={() => setConfirmOpen(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="error-banner" role="alert">
          <div>
            <strong>AI request failed:</strong> {error}
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={loading || !llmConfigured}
            onClick={() => handleConfirmSend(true)}
          >
            Retry
          </button>
        </div>
      )}

      {result && (
        <div className="ai-result">
          <div className="ai-label-row">
            <span className="ai-badge">{result.label}</span>
            {result.cached && <span className="kind-tag">Cached</span>}
            <span className="muted-note">
              Model: <code>{result.model}</code> · Risk stays <strong>{result.risk_level}</strong> (unchanged)
            </span>
          </div>
          <p className="ai-explanation">{result.explanation}</p>
          {result.suggested_tests.length > 0 && (
            <>
              <h4>Suggested tests to run or add</h4>
              <ul className="plain-list">
                {result.suggested_tests.map((test, idx) => (
                  <li key={idx}>{test}</li>
                ))}
              </ul>
            </>
          )}
          <p className="muted-note">
            Sent: <code>{result.sent_summary.function_file}</code> lines{" "}
            <code>{result.sent_summary.function_lines}</code>
            {result.sent_summary.snippet_truncated ? " (truncated)" : ""} +{" "}
            {result.sent_summary.direct_callers_sent}/{result.sent_summary.direct_callers_total} direct callers.
          </p>
        </div>
      )}
    </div>
  );
}
