export const API_BASE = import.meta.env.VITE_API_URL || '/api/v1';
export const DEFAULT_LAT = import.meta.env.VITE_DEFAULT_LAT || '16.3067';
export const DEFAULT_LON = import.meta.env.VITE_DEFAULT_LON || '80.4365';

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  form?: boolean;
  token?: string;
}

export class ApiRequestError extends Error {
  constructor(readonly status: number, readonly code?: string, readonly detail?: string) {
    super(detail || 'Request unavailable');
  }
}

export async function apiRequest<T = unknown>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, form = false, token } = opts;
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body && !form) headers['Content-Type'] = 'application/json';

  const res = await fetch(API_BASE + path, {
    method,
    headers,
    body: body ? (form ? (body as BodyInit) : JSON.stringify(body)) : undefined,
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => null);
    const detail = typeof errBody?.detail === 'string' ? errBody.detail : undefined;
    throw new ApiRequestError(res.status, typeof errBody?.code === 'string' ? errBody.code : undefined, detail);
  }
  return await res.json() as T;
}
