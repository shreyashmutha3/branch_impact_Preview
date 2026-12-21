import type { ExplainResponse, HealthResponse, ImpactResponse } from "./types";

async function parseError(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data?.detail === "string") return data.detail;
    if (typeof data?.error === "string") return data.error;
    return `Request failed with HTTP ${response.status}`;
  } catch {
    return `Request failed with HTTP ${response.status}`;
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch("/api/health");
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json();
}

export async function fetchImpact(refresh = false): Promise<ImpactResponse> {
  const url = refresh ? "/api/impact?refresh=true" : "/api/impact";
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json();
}

export async function explainFunction(functionId: string, forceRefresh = false): Promise<ExplainResponse> {
  const response = await fetch("/api/explain", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      function_id: functionId,
      confirm_send: true,
      force_refresh: forceRefresh,
    }),
  });
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json();
}
