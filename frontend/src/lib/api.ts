import { API_BASE_URL } from "./config";
import type {
  Conversation,
  ConversationDetail,
  DocumentItem,
  MessageFeedback,
  ModelInfo,
  UserPreferences,
} from "@/types";

const GUEST_ID_KEY = "nova_guest_id";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

export function getOrCreateGuestId(): string {
  if (typeof window === "undefined") return "server-guest";
  let guestId = window.localStorage.getItem(GUEST_ID_KEY);
  if (!guestId || !/^[a-zA-Z0-9_-]{8,64}$/.test(guestId)) {
    guestId =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `guest-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(GUEST_ID_KEY, guestId);
  }
  return guestId;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: string; message?: string };
    return data.detail || data.message || `Request failed (${response.status})`;
  } catch {
    return `Request failed (${response.status})`;
  }
}

const DEFAULT_REQUEST_TIMEOUT_MS = 45_000;

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS,
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("X-Nova-Guest-Id", getOrCreateGuestId());
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  const timeoutController = new AbortController();
  let didTimeout = false;
  const timer = setTimeout(() => {
    didTimeout = true;
    timeoutController.abort();
  }, timeoutMs);

  const callerSignal = options.signal;
  const onCallerAbort = () => timeoutController.abort();
  if (callerSignal) {
    if (callerSignal.aborted) {
      clearTimeout(timer);
      throw new ApiError(0, "Request was cancelled.");
    }
    callerSignal.addEventListener("abort", onCallerAbort, { once: true });
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      credentials: "include",
      signal: timeoutController.signal,
    });
  } catch {
    if (didTimeout) {
      throw new ApiError(
        408,
        "The server is taking too long to respond. Please try again.",
      );
    }
    throw new ApiError(0, "Unable to reach the NOVA AI backend server.");
  } finally {
    clearTimeout(timer);
    if (callerSignal) {
      callerSignal.removeEventListener("abort", onCallerAbort);
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const api = {
  health: () =>
    apiFetch<{
      status: string;
      backend?: string;
      database?: string;
      guest_mode?: string;
      service: string;
    }>("/health", {}, 35_000),

  getPreferences: () => apiFetch<UserPreferences>("/preferences"),
  updatePreferences: (payload: Partial<UserPreferences>) =>
    apiFetch<UserPreferences>("/preferences", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listModels: () => apiFetch<{ models: ModelInfo[]; default_model: string }>("/models"),

  listConversations: (query?: string) => {
    const qs = query?.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
    return apiFetch<Conversation[]>(`/conversations${qs}`);
  },

  createConversation: (payload: { title?: string; model?: string }) =>
    apiFetch<Conversation>("/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getConversation: (id: string) => apiFetch<ConversationDetail>(`/conversations/${id}`),

  updateConversation: (
    id: string,
    payload: { title?: string; model?: string; is_pinned?: boolean; system_prompt_override?: string | null },
  ) =>
    apiFetch<Conversation>(`/conversations/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteConversation: (id: string) =>
    apiFetch<void>(`/conversations/${id}`, { method: "DELETE" }),

  exportConversationUrl: (id: string, format: "markdown" | "json") =>
    `${API_BASE_URL}/conversations/${id}/export?format=${format}`,

  setMessageFeedback: (messageId: string, feedback: MessageFeedback) =>
    apiFetch<{ id: string; feedback: MessageFeedback }>(`/messages/${messageId}/feedback`, {
      method: "PATCH",
      body: JSON.stringify({ feedback }),
    }),

  listDocuments: () => apiFetch<DocumentItem[]>("/documents"),

  uploadDocument: (file: File, conversationId?: string | null) => {
    const formData = new FormData();
    formData.append("file", file);
    if (conversationId) {
      formData.append("conversation_id", conversationId);
    }
    return apiFetch<DocumentItem>("/documents/upload", {
      method: "POST",
      body: formData,
    });
  },

  deleteDocument: (id: string) =>
    apiFetch<void>(`/documents/${id}`, { method: "DELETE" }),

  transcribeAudio: (audioBlob: Blob, filename = "recording.webm") => {
    const formData = new FormData();
    formData.append("file", audioBlob, filename);
    return apiFetch<{ text: string }>("/voice/transcribe", {
      method: "POST",
      body: formData,
    });
  },

  synthesizeSpeech: async (text: string, voice?: string): Promise<Blob> => {
    const headers = new Headers({
      "Content-Type": "application/json",
      "X-Nova-Guest-Id": getOrCreateGuestId(),
    });

    const response = await fetch(`${API_BASE_URL}/voice/synthesize`, {
      method: "POST",
      headers,
      credentials: "include",
      body: JSON.stringify({ text, voice }),
    });
    if (!response.ok) {
      throw new ApiError(response.status, await parseErrorMessage(response));
    }
    return response.blob();
  },
};
