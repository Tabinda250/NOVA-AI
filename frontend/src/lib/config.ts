function normalizeApiBaseUrl(raw?: string): string {
  const trimmed = (raw ?? "").trim().replace(/\/+$/, "");
  if (!trimmed) {
    return "http://127.0.0.1:8000/api/v1";
  }
  return trimmed.endsWith("/api/v1") ? trimmed : `${trimmed}/api/v1`;
}

export const APP_NAME = (process.env.NEXT_PUBLIC_APP_NAME ?? "").trim() || "NOVA AI";
export const API_BASE_URL = normalizeApiBaseUrl(process.env.NEXT_PUBLIC_API_BASE_URL);
