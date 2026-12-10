import { API_BASE_URL } from "./config";
import { ApiError, getOrCreateGuestId } from "./api";

export interface StreamHandlers {
  onStart?: (data: { user_message_id?: string; assistant_message_id?: string }) => void;
  onToken: (delta: string) => void;
  onTitle?: (title: string) => void;
  onDone?: (data: { message_id?: string; model?: string }) => void;
  onError?: (message: string) => void;
}

export async function streamChatEndpoint(
  path: string,
  body: Record<string, unknown>,
  handlers: StreamHandlers,
  signal: AbortSignal,
): Promise<void> {
  const headers = new Headers({
    "Content-Type": "application/json",
    Accept: "text/event-stream",
    "X-Nova-Guest-Id": getOrCreateGuestId(),
  });

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: "POST",
      headers,
      credentials: "include",
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") {
      return;
    }
    throw new ApiError(0, "Unable to connect to the NOVA AI streaming endpoint.");
  }

  if (!response.ok) {
    let detail = `Streaming request failed (${response.status})`;
    try {
      const parsed = (await response.json()) as { detail?: string };
      if (parsed.detail) detail = parsed.detail;
    } catch {
      // ignore non-json body
    }
    throw new ApiError(response.status, detail);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new ApiError(500, "Streaming response body is unavailable.");
  }

  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";

    for (const rawLine of lines) {
      const line = rawLine.trimEnd();
      if (line === "") {
        currentEvent = "message";
        continue;
      }
      if (line.startsWith("event:")) {
        currentEvent = line.slice(6).trim();
        continue;
      }
      if (line.startsWith("data:")) {
        const dataStr = line.slice(5).trim();
        if (!dataStr || dataStr === "[DONE]") continue;
        try {
          const payload = JSON.parse(dataStr) as Record<string, unknown>;
          if (currentEvent === "start") {
            handlers.onStart?.(payload as { user_message_id?: string; assistant_message_id?: string });
          } else if (currentEvent === "token" || typeof payload.delta === "string") {
            handlers.onToken(String(payload.delta ?? ""));
          } else if (currentEvent === "title" && typeof payload.title === "string") {
            handlers.onTitle?.(payload.title);
          } else if (currentEvent === "done") {
            handlers.onDone?.(payload as { message_id?: string; model?: string });
          } else if (currentEvent === "error") {
            handlers.onError?.(String(payload.detail ?? payload.error ?? "Streaming error"));
          }
        } catch {
          // ignore malformed partial frame
        }
      }
    }
  }
}
