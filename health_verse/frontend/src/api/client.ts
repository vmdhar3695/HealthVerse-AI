export const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1';
export const SWAGGER_URL = import.meta.env.VITE_SWAGGER_URL || 'http://127.0.0.1:8000/docs';
export const REDOC_URL = import.meta.env.VITE_REDOC_URL || 'http://127.0.0.1:8000/redoc';
export const DEFAULT_LAT = import.meta.env.VITE_DEFAULT_LAT || '16.3067';
export const DEFAULT_LON = import.meta.env.VITE_DEFAULT_LON || '80.4365';

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  form?: boolean;
  token?: string;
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
  const data = await res.json();
  if (!res.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data));
  }
  return data as T;
}
