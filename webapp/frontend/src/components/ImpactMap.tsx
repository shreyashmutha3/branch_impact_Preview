import type { ChangedFunction } from "../types";

interface ImpactMapProps {
  fn: ChangedFunction;
}

function shortLabel(text: string, maxLen = 28): string {
  if (text.length <= maxLen) return text;
  return "…" + text.slice(-(maxLen - 1));
}

function curvePath(x1: number, y1: number, x2: number, y2: number): string {
  const midX = (x1 + x2) / 2;
  return `M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`;
}

export function ImpactMap({ fn }: ImpactMapProps) {
  const routes = fn.routes.slice(0, 4);
  const callers = fn.callers.slice(0, 6);
  const tests = fn.related_tests.slice(0, 4);

  const extraRoutes = fn.routes.length - routes.length;
  const extraCallers = fn.callers.length - callers.length;
  const extraTests = fn.related_tests.length - tests.length;

  const rightCount = Math.max(1, callers.length + tests.length);
  const leftCount = Math.max(1, routes.length);
  const rowCount = Math.max(leftCount, rightCount, 3);
  const height = Math.max(230, rowCount * 48 + 48);
  const centerY = height / 2;

  const riskColor =
    fn.risk.level === "High"
      ? "#f87171"
      : fn.risk.level === "Medium"
      ? "#fbbf24"
      : "#34d399";

  const riskFill =
    fn.risk.level === "High"
      ? "rgba(248, 113, 113, 0.14)"
      : fn.risk.level === "Medium"
      ? "rgba(251, 191, 36, 0.14)"
      : "rgba(52, 211, 153, 0.14)";

  const routeGap = routes.length > 1 ? (height - 80) / (routes.length - 1) : 0;
  const rightItems: Array<{ kind: "caller" | "test"; label: string; sub: string; dashed: boolean }> = [
    ...callers.map((c) => ({
      kind: "caller" as const,
      label: `${c.in}()`,
      sub: `${shortLabel(c.file, 24)}:${c.line} · ${c.confidence}`,
      dashed: c.confidence !== "likely",
    })),
    ...tests.map((t) => ({
      kind: "test" as const,
      label: shortLabel(t, 28),
      sub: "related test match",
      dashed: true,
    })),
  ];
  const rightGap = rightItems.length > 1 ? (height - 70) / (rightItems.length - 1) : 0;

  return (
    <div className="impact-map-card">
      <div className="section-head">
        <h3>Impact Map</h3>
        <span className="legend">
          <span className="legend-dot likely" /> likely
          <span className="legend-line" /> uncertain / test match
        </span>
      </div>
      <div className="svg-scroll">
        <svg
          viewBox={`0 0 780 ${height}`}
          className="impact-svg"
          role="img"
          aria-label={`Impact map for ${fn.name}`}
        >
          {/* Routes -> Function */}
          {routes.map((r, i) => {
            const y = routes.length === 1 ? centerY : 40 + i * routeGap;
            return (
              <g key={`${r.method}-${r.path}-${i}`}>
                <path d={curvePath(206, y, 294, centerY)} fill="none" stroke="#60a5fa" strokeWidth="1.6" />
                <rect x="14" y={y - 18} width="192" height="36" rx="8" fill="#172033" stroke="#3b82f6" />
                <text x="26" y={y - 2} fill="#93c5fd" fontSize="11" fontWeight="700">
                  {r.method}
                </text>
                <text x="26" y={y + 12} fill="#e2e8f0" fontSize="10.5">
                  {shortLabel(r.path, 25)}
                </text>
              </g>
            );
          })}
          {routes.length === 0 && (
            <g>
              <rect
                x="14"
                y={centerY - 18}
                width="192"
                height="36"
                rx="8"
                fill="rgba(148,163,184,0.06)"
                stroke="#334155"
                strokeDasharray="4,3"
              />
              <text x="110" y={centerY + 4} textAnchor="middle" fill="#64748b" fontSize="11">
                No API routes detected
              </text>
            </g>
          )}

          {/* Changed Function (center) */}
          <rect
            x="294"
            y={centerY - 40}
            width="186"
            height="80"
            rx="12"
            fill={riskFill}
            stroke={riskColor}
            strokeWidth="2"
          />
          <text x="387" y={centerY - 14} textAnchor="middle" fill={riskColor} fontSize="10" fontWeight="700">
            {fn.risk.level.toUpperCase()} RISK · {fn.kind.toUpperCase()}
          </text>
          <text x="387" y={centerY + 7} textAnchor="middle" fill="#f8fafc" fontSize="13" fontWeight="700">
            {shortLabel(fn.name, 20)}
          </text>
          <text x="387" y={centerY + 25} textAnchor="middle" fill="#94a3b8" fontSize="10">
            {shortLabel(fn.file, 26)}
          </text>

          {/* Function -> Callers & Tests */}
          {rightItems.map((item, i) => {
            const y = rightItems.length === 1 ? centerY : 35 + i * rightGap;
            const stroke = item.kind === "caller" ? "#818cf8" : "#34d399";
            const fill = item.kind === "caller" ? "#1b1e34" : "#122723";
            return (
              <g key={`${item.kind}-${item.label}-${i}`}>
                <path
                  d={curvePath(480, centerY, 536, y)}
                  fill="none"
                  stroke={stroke}
                  strokeWidth="1.5"
                  strokeDasharray={item.dashed ? "5,4" : undefined}
                />
                <rect x="536" y={y - 18} width="230" height="36" rx="8" fill={fill} stroke={stroke} />
                <text x="548" y={y - 2} fill="#f1f5f9" fontSize="11" fontWeight="600">
                  {shortLabel(item.label, 29)}
                </text>
                <text x="548" y={y + 12} fill="#94a3b8" fontSize="9.5">
                  {item.sub}
                </text>
              </g>
            );
          })}
          {rightItems.length === 0 && (
            <g>
              <rect
                x="536"
                y={centerY - 18}
                width="230"
                height="36"
                rx="8"
                fill="rgba(148,163,184,0.06)"
                stroke="#334155"
                strokeDasharray="4,3"
              />
              <text x="651" y={centerY + 4} textAnchor="middle" fill="#64748b" fontSize="11">
                No callers or tests found
              </text>
            </g>
          )}
        </svg>
      </div>
      {(extraRoutes > 0 || extraCallers > 0 || extraTests > 0) && (
        <p className="muted-note">
          Showing preview on map
          {extraRoutes > 0 ? ` (+${extraRoutes} more routes)` : ""}
          {extraCallers > 0 ? ` (+${extraCallers} more callers)` : ""}
          {extraTests > 0 ? ` (+${extraTests} more tests)` : ""}. Full lists are below.
        </p>
      )}
    </div>
  );
}
