import { loadRuntimeConfig } from "./config";
import type { AuditTrace, DecisionEvent, FlowResponse, InvocationEvent, PageResponse, RawEvent, Violation } from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, params?: Record<string, string | number | boolean | undefined>): Promise<T> {
  const config = await loadRuntimeConfig();
  const url = new URL(config.apiBaseUrl.replace(/\/$/, "") + path);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }

  const response = await fetch(url.toString(), {
    headers: { "x-api-key": config.apiKey },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.message || body.detail || message;
    } catch {
      // ignore - use default message
    }
    throw new ApiError(response.status, message);
  }

  return response.json();
}

export const api = {
  listTraces: (
    orgId: string,
    params?: { trace_status?: string; start_time?: string; end_time?: string; limit?: number; next_token?: string }
  ) => request<PageResponse<AuditTrace>>(`/orgs/${encodeURIComponent(orgId)}/traces`, params),

  getTrace: (orgId: string, traceId: string) =>
    request<AuditTrace>(`/orgs/${encodeURIComponent(orgId)}/traces/${encodeURIComponent(traceId)}`),

  listTracesByTransaction: (transactionId: string, params?: { limit?: number; next_token?: string }) =>
    request<PageResponse<AuditTrace>>(`/transactions/${encodeURIComponent(transactionId)}/traces`, params),

  getTraceFlow: (orgId: string, traceId: string) =>
    request<FlowResponse>(`/traces/${encodeURIComponent(traceId)}/flow`, { org_id: orgId }),

  listInvocationsByAgent: (
    agentId: string,
    params?: { start_time?: string; end_time?: string; limit?: number; next_token?: string }
  ) => request<PageResponse<InvocationEvent>>(`/agents/${encodeURIComponent(agentId)}/invocations`, params),

  listInvocationsBySession: (sessionId: string, params?: { limit?: number; next_token?: string }) =>
    request<PageResponse<InvocationEvent>>(`/sessions/${encodeURIComponent(sessionId)}/invocations`, params),

  listInvocationsByTeam: (
    orgId: string,
    teamId: string,
    params?: { start_time?: string; end_time?: string; limit?: number; next_token?: string }
  ) =>
    request<PageResponse<InvocationEvent>>(
      `/orgs/${encodeURIComponent(orgId)}/teams/${encodeURIComponent(teamId)}/invocations`,
      params
    ),

  listViolations: (
    orgId: string,
    params?: {
      violation_type?: string;
      is_resolved?: boolean;
      start_time?: string;
      end_time?: string;
      limit?: number;
      next_token?: string;
    }
  ) => request<PageResponse<Violation>>(`/orgs/${encodeURIComponent(orgId)}/violations`, params),

  listViolationsByTeam: (orgId: string, teamId: string, params?: { limit?: number; next_token?: string }) =>
    request<PageResponse<Violation>>(
      `/orgs/${encodeURIComponent(orgId)}/teams/${encodeURIComponent(teamId)}/violations`,
      params
    ),

  getRawEvent: (s3Key: string) => request<RawEvent>(`/events/raw`, { s3_key: s3Key }),
};

// Re-exported so callers doing `catch` blocks don't need a second import.
export type { DecisionEvent };
