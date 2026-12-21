import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchHealth, fetchImpact } from "./api";
import { ExplainPanel } from "./components/ExplainPanel";
import { ImpactMap } from "./components/ImpactMap";
import type { ChangedFunction, ChangeKind, HealthResponse, ImpactResponse, RiskLevel } from "./types";

type RiskFilter = "All" | RiskLevel;
type KindFilter = "all" | ChangeKind;
type SortMode = "risk" | "name" | "callers" | "kind";

const PAGE_SIZE = 40;
const CALLER_PREVIEW = 15;
const RISK_RANK: Record<RiskLevel, number> = { High: 0, Medium: 1, Low: 2 };

function buildMarkdownSummary(fn: ChangedFunction): string {
  const lines = [
    `### \`${fn.name}\` (${fn.kind}) in \`${fn.file}:${fn.start_line}-${fn.end_line}\``,
    `- **Risk:** ${fn.risk.level} — ${fn.risk.reason}`,
  ];
  if (fn.routes.length > 0) {
    lines.push("- **API routes:** " + fn.routes.map((r) => `\`${r.method} ${r.path}\``).join(", "));
  }
  if (fn.callers.length > 0) {
    lines.push("- **Direct non-test callers:**");
    for (const c of fn.callers) {
      lines.push(`  - \`${c.file}:${c.line}\` in \`${c.in}\` (${c.confidence})`);
    }
  } else {
    lines.push("- **Direct non-test callers:** none found");
  }
  if (fn.related_tests.length > 0) {
    lines.push("- **Related tests (not coverage):** " + fn.related_tests.map((t) => `\`${t}\``).join(", "));
  } else {
    lines.push("- **Related tests:** none found");
  }
  return lines.join("\n");
}

function buildPytestHint(fn: ChangedFunction): string | null {
  const files = Array.from(
    new Set(
      fn.related_tests
        .map((t) => t.split(":")[0])
        .filter((f) => {
          const name = f.split("/").pop() ?? "";
          return name.startsWith("test_") || name.endsWith("_test.py");
        })
    )
  );
  if (files.length === 0) return null;
  return `pytest ${files.join(" ")}`;
}

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [impact, setImpact] = useState<ImpactResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState<RiskFilter>("All");
  const [kindFilter, setKindFilter] = useState<KindFilter>("all");
  const [onlyUntested, setOnlyUntested] = useState(false);
  const [sortMode, setSortMode] = useState<SortMode>("risk");
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [showAllCallers, setShowAllCallers] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const loadData = useCallback(async (forceRefresh = false) => {
    setLoading(true);
    setError(null);
    try {
      const [healthData, impactData] = await Promise.all([fetchHealth(), fetchImpact(forceRefresh)]);
      setHealth(healthData);
      setImpact(impactData);
      setSelectedId((prev) => {
        if (prev && impactData.functions.some((f) => f.id === prev)) return prev;
        return impactData.functions[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load impact data.");
      try {
        setHealth(await fetchHealth());
      } catch {
        // Keep primary error message.
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData(false);
  }, [loadData]);

  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [search, riskFilter, kindFilter, onlyUntested, sortMode]);

  useEffect(() => {
    setShowAllCallers(false);
  }, [selectedId]);

  const filtered = useMemo(() => {
    if (!impact) return [];
    const q = search.trim().toLowerCase();
    const list = impact.functions.filter((fn) => {
      if (riskFilter !== "All" && fn.risk.level !== riskFilter) return false;
      if (kindFilter !== "all" && fn.kind !== kindFilter) return false;
      if (onlyUntested && fn.related_tests.length > 0) return false;
      if (!q) return true;
      const haystack = [
        fn.name,
        fn.file,
        fn.kind,
        fn.risk.reason,
        ...fn.routes.map((r) => `${r.method} ${r.path}`),
        ...fn.callers.map((c) => `${c.file} ${c.in}`),
        ...fn.related_tests,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    return [...list].sort((a, b) => {
      if (sortMode === "name") return a.name.localeCompare(b.name) || a.file.localeCompare(b.file);
      if (sortMode === "callers") return b.callers.length - a.callers.length || RISK_RANK[a.risk.level] - RISK_RANK[b.risk.level];
      if (sortMode === "kind") return a.kind.localeCompare(b.kind) || RISK_RANK[a.risk.level] - RISK_RANK[b.risk.level];
      return RISK_RANK[a.risk.level] - RISK_RANK[b.risk.level] || a.file.localeCompare(b.file) || a.name.localeCompare(b.name);
    });
  }, [impact, search, riskFilter, kindFilter, onlyUntested, sortMode]);

  const visibleList = useMemo(() => filtered.slice(0, visibleCount), [filtered, visibleCount]);

  const selected = useMemo(() => {
    if (filtered.length === 0) return null;
    return filtered.find((f) => f.id === selectedId) ?? filtered[0];
  }, [filtered, selectedId]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      if (target && ["INPUT", "SELECT", "TEXTAREA", "BUTTON"].includes(target.tagName)) return;
      if (filtered.length === 0) return;
      const idx = filtered.findIndex((f) => f.id === selected?.id);
      if (e.key === "ArrowDown" && idx < filtered.length - 1) {
        e.preventDefault();
        setSelectedId(filtered[idx + 1].id);
      } else if (e.key === "ArrowUp" && idx > 0) {
        e.preventDefault();
        setSelectedId(filtered[idx - 1].id);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [filtered, selected]);

  async function copyText(text: string, key: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1500);
    } catch {
      // Clipboard may be blocked on some browser contexts.
    }
  }

  function clearFilters() {
    setSearch("");
    setRiskFilter("All");
    setKindFilter("all");
    setOnlyUntested(false);
    setSortMode("risk");
  }

  const hasActiveFilters = Boolean(search.trim()) || riskFilter !== "All" || kindFilter !== "all" || onlyUntested;
  const summary = impact?.summary;
  const pytestHint = selected ? buildPytestHint(selected) : null;
  const callersToShow = selected ? (showAllCallers ? selected.callers : selected.callers.slice(0, CALLER_PREVIEW)) : [];

  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <div className="title-row">
            <h1>Branch Impact Preview</h1>
            <span className="proto-pill">Prototype</span>
            {impact?.cached && <span className="kind-tag">Cached</span>}
          </div>
          <p className="subtitle">
            {impact ? (
              <>
                Repository: <code>{impact.repo_name}</code> · Base: <code>{impact.base}</code> · Local AST &amp; Git
                analysis
              </>
            ) : (
              "Local pre-push impact preview for Python changes"
            )}
          </p>
        </div>
        <div className="topbar-actions">
          <span className={`status-chip ${health?.llm_configured ? "chip-ok" : "chip-muted"}`}>
            {health?.llm_configured ? `AI ready (${health.llm_model})` : "Local only (no AI key)"}
          </span>
          <button type="button" className="btn btn-ghost" disabled={loading} onClick={() => loadData(true)}>
            {loading ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </header>

      {/* Risk summary cards */}
      {summary && (
        <section className="summary-grid" aria-label="Risk summary">
          <button
            type="button"
            className={`summary-card ${riskFilter === "All" ? "active" : ""}`}
            onClick={() => setRiskFilter("All")}
          >
            <span className="summary-label">Changed functions</span>
            <span className="summary-value">{summary.total}</span>
            <span className="summary-sub">
              +{summary.added} added · ~{summary.modified} mod · −{summary.removed} rem
            </span>
          </button>
          <button
            type="button"
            className={`summary-card risk-high ${riskFilter === "High" ? "active" : ""}`}
            onClick={() => setRiskFilter((v) => (v === "High" ? "All" : "High"))}
          >
            <span className="summary-label">High risk</span>
            <span className="summary-value">{summary.risk_high}</span>
            <span className="summary-sub">Exposed, no related tests</span>
          </button>
          <button
            type="button"
            className={`summary-card risk-medium ${riskFilter === "Medium" ? "active" : ""}`}
            onClick={() => setRiskFilter((v) => (v === "Medium" ? "All" : "Medium"))}
          >
            <span className="summary-label">Medium risk</span>
            <span className="summary-value">{summary.risk_medium}</span>
            <span className="summary-sub">Exposed, tests matched</span>
          </button>
          <button
            type="button"
            className={`summary-card risk-low ${riskFilter === "Low" ? "active" : ""}`}
            onClick={() => setRiskFilter((v) => (v === "Low" ? "All" : "Low"))}
          >
            <span className="summary-label">Low risk</span>
            <span className="summary-value">{summary.risk_low}</span>
            <span className="summary-sub">No callers or routes found</span>
          </button>
        </section>
      )}

      {/* Loading state */}
      {loading && (
        <div className="state-card">
          <div className="spinner" aria-hidden="true" />
          <p>Analysing repository changes via local API…</p>
        </div>
      )}

      {/* Error state */}
      {!loading && error && (
        <div className="state-card state-error" role="alert">
          <h2>Could not load impact report</h2>
          <p>{error}</p>
          <button type="button" className="btn btn-primary" onClick={() => loadData(true)}>
            Retry
          </button>
        </div>
      )}

      {/* Empty repo state */}
      {!loading && !error && impact && impact.functions.length === 0 && (
        <div className="state-card">
          <h2>No changed Python functions found</h2>
          <p>
            Working tree matches base <code>{impact.base}</code> for Python functions. Edit a function in{" "}
            <code>{impact.repo_name}</code> and click Refresh.
          </p>
        </div>
      )}

      {/* Main workspace */}
      {!loading && !error && impact && impact.functions.length > 0 && (
        <>
          <section className="filter-bar" aria-label="Search and filters">
            <input
              type="search"
              className="search-input"
              placeholder="Search function, file, route, caller, or test…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              className="filter-select"
              aria-label="Filter by risk"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value as RiskFilter)}
            >
              <option value="All">All risk levels</option>
              <option value="High">High risk</option>
              <option value="Medium">Medium risk</option>
              <option value="Low">Low risk</option>
            </select>
            <select
              className="filter-select"
              aria-label="Filter by change kind"
              value={kindFilter}
              onChange={(e) => setKindFilter(e.target.value as KindFilter)}
            >
              <option value="all">All changes</option>
              <option value="added">Added</option>
              <option value="modified">Modified</option>
              <option value="removed">Removed</option>
            </select>
            <select
              className="filter-select"
              aria-label="Sort functions"
              value={sortMode}
              onChange={(e) => setSortMode(e.target.value as SortMode)}
            >
              <option value="risk">Sort: Risk</option>
              <option value="callers">Sort: Most callers</option>
              <option value="name">Sort: Name (A–Z)</option>
              <option value="kind">Sort: Change kind</option>
            </select>
            <label className="toggle-label">
              <input
                type="checkbox"
                checked={onlyUntested}
                onChange={(e) => setOnlyUntested(e.target.checked)}
              />
              No related tests only
            </label>
            {hasActiveFilters && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={clearFilters}>
                Reset
              </button>
            )}
          </section>

          <div className="workspace">
            <aside className="fn-list" aria-label="Changed functions">
              <div className="list-head">
                Showing {visibleList.length} of {filtered.length}
                {filtered.length !== impact.functions.length ? ` (filtered from ${impact.functions.length})` : ""}
              </div>
              {filtered.length === 0 ? (
                <div className="empty-inline">
                  <p>No functions match your filters.</p>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={clearFilters}>
                    Clear filters
                  </button>
                </div>
              ) : (
                <>
                  {visibleList.map((fn) => {
                    const isActive = selected?.id === fn.id;
                    return (
                      <button
                        key={fn.id}
                        type="button"
                        className={`fn-item ${isActive ? "selected" : ""}`}
                        onClick={() => setSelectedId(fn.id)}
                      >
                        <div className="fn-item-top">
                          <span className="fn-name">{fn.name}</span>
                          <span className={`risk-badge badge-${fn.risk.level.toLowerCase()}`}>
                            {fn.risk.level}
                          </span>
                        </div>
                        <div className="fn-file">
                          {fn.file}:{fn.start_line}
                        </div>
                        <div className="fn-meta">
                          <span className="kind-tag">{fn.kind}</span>
                          <span>{fn.callers.length} callers</span>
                          <span>{fn.routes.length} routes</span>
                          <span>{fn.related_tests.length} tests</span>
                        </div>
                      </button>
                    );
                  })}
                  {filtered.length > visibleList.length && (
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm show-more-btn"
                      onClick={() => setVisibleCount((n) => n + PAGE_SIZE)}
                    >
                      Show {Math.min(PAGE_SIZE, filtered.length - visibleList.length)} more
                    </button>
                  )}
                </>
              )}
            </aside>

            <main className="details-panel">
              {selected ? (
                <>
                  <div className="detail-header">
                    <div>
                      <div className="title-row">
                        <h2>
                          <code>{selected.name}</code>
                        </h2>
                        <span className={`risk-badge badge-${selected.risk.level.toLowerCase()}`}>
                          {selected.risk.level} risk
                        </span>
                        <span className="kind-tag">{selected.kind}</span>
                      </div>
                      <p className="detail-path">
                        <code>
                          {selected.file}:{selected.start_line}&ndash;{selected.end_line}
                        </code>
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => copyText(buildMarkdownSummary(selected), "md")}
                    >
                      {copiedKey === "md" ? "Copied!" : "Copy Markdown"}
                    </button>
                  </div>

                  <div className={`risk-reason-box box-${selected.risk.level.toLowerCase()}`}>
                    <strong>Why {selected.risk.level} risk:</strong> {selected.risk.reason}
                  </div>

                  <ImpactMap fn={selected} />

                  <ExplainPanel fn={selected} health={health} />

                  <div className="detail-grid">
                    <div className="info-card">
                      <h3>API Routes ({selected.routes.length})</h3>
                      {selected.routes.length === 0 ? (
                        <p className="muted-note">No FastAPI routes detected on this function.</p>
                      ) : (
                        <ul className="plain-list">
                          {selected.routes.map((r, i) => (
                            <li key={i}>
                              <span className="method-pill">{r.method}</span> <code>{r.path}</code>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>

                    <div className="info-card">
                      <div className="section-head">
                        <h3>Direct Non-Test Callers ({selected.callers.length})</h3>
                        {selected.callers.length > CALLER_PREVIEW && (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => setShowAllCallers((v) => !v)}
                          >
                            {showAllCallers ? "Show fewer" : `Show all (${selected.callers.length})`}
                          </button>
                        )}
                      </div>
                      {selected.callers.length === 0 ? (
                        <p className="muted-note">No direct non-test callers found.</p>
                      ) : (
                        <ul className="caller-list">
                          {callersToShow.map((c, i) => {
                            const ref = `${c.file}:${c.line}`;
                            return (
                              <li key={`${ref}-${i}`} className="caller-row">
                                <div className="caller-main">
                                  <button
                                    type="button"
                                    className="code-btn"
                                    title="Click to copy file:line"
                                    onClick={() => copyText(ref, ref)}
                                  >
                                    {copiedKey === ref ? "Copied!" : ref}
                                  </button>{" "}
                                  <span className="caller-in">
                                    in <code>{c.in}</code>
                                  </span>
                                </div>
                                <span
                                  className={`conf-pill ${c.confidence === "likely" ? "conf-likely" : "conf-weak"}`}
                                >
                                  {c.confidence}
                                </span>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                    </div>
                  </div>

                  <div className="info-card">
                    <div className="section-head">
                      <h3>Related Tests ({selected.related_tests.length})</h3>
                      {pytestHint && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => copyText(pytestHint, "pytest")}
                        >
                          {copiedKey === "pytest" ? "Copied pytest!" : "Copy pytest command"}
                        </button>
                      )}
                    </div>
                    {selected.related_tests.length === 0 ? (
                      <p className="inline-warn">
                        No related tests found (note: matches are by call or URL, not coverage).
                      </p>
                    ) : (
                      <>
                        <p className="muted-note">Matched by function call or HTTP URL &mdash; not code coverage.</p>
                        {pytestHint && (
                          <div className="cmd-hint">
                            <code>{pytestHint}</code>
                          </div>
                        )}
                        <ul className="plain-list test-chips">
                          {selected.related_tests.map((t) => (
                            <li key={t}>
                              <button
                                type="button"
                                className="code-btn"
                                title="Click to copy test path"
                                onClick={() => copyText(t, t)}
                              >
                                {copiedKey === t ? "Copied!" : t}
                              </button>
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                  </div>
                </>
              ) : (
                <div className="empty-inline">Select a function from the list to inspect its impact.</div>
              )}
            </main>
          </div>
        </>
      )}

      {/* Warnings & Limits */}
      {impact && impact.warnings.length > 0 && (
        <section className="warnings-box">
          <h3>Parse Warnings ({impact.warnings.length})</h3>
          <ul className="plain-list">
            {impact.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </section>
      )}

      <footer className="footer-note">
        <strong>Prototype limits:</strong>{" "}
        {impact
          ? impact.limits.join(" · ")
          : "Python only. Matched by name and URL; not code coverage. Prototype, not production software."}
      </footer>
    </div>
  );
}
