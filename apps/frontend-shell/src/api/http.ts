const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

interface ApiErrorEnvelope {
  detail?: unknown;
  code?: string;
  message?: string;
  hint?: string;
  request_id?: string;
}

async function readError(response: Response): Promise<Error> {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    try {
      const payload = (await response.json()) as ApiErrorEnvelope;
      const message = String(payload.message ?? payload.detail ?? `Request failed: ${response.status}`);
      const extras = [payload.code ? `code=${payload.code}` : "", payload.request_id ? `request_id=${payload.request_id}` : ""]
        .filter(Boolean)
        .join(" ");
      return new Error(extras ? `${message} (${extras})` : message);
    } catch {
      // fall through to plain-text read below
    }
  }
  const detail = await response.text();
  return new Error(detail || `Request failed: ${response.status}`);
}

export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {})
    }
  });
  if (!response.ok) {
    throw await readError(response);
  }
  return (await response.json()) as T;
}

export async function fetchBlob(path: string, init?: RequestInit): Promise<Blob> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    throw await readError(response);
  }
  return await response.blob();
}

export { API_BASE };
