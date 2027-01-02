export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";
export type UserContext = { user_id: string; society_id: string; society_name: string; role: string; flat_id: string | null };
export type Session = { user: UserContext };

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isMultipart = typeof FormData !== "undefined" && init.body instanceof FormData;
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: isMultipart
      ? { ...init.headers }
      : { "Content-Type": "application/json", ...init.headers },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || body.error?.message || `Request failed (${response.status})`);
  return body as T;
}
export const login = (email: string, password: string, role: string) =>
  api<Session>("/auth/login", { method: "POST", body: JSON.stringify({ email, password, role }) });
