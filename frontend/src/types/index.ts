export type ThemeMode = "dark" | "light";

export type ResponseStyle = "balanced" | "concise" | "detailed" | "technical";

export type VoiceName = "alloy" | "echo" | "fable" | "onyx" | "nova" | "shimmer";

export interface User {
  id: string;
  email: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

export interface UserPreferences {
  theme: ThemeMode;
  default_model: string;
  system_instructions: string;
  temperature: number;
  response_style: ResponseStyle;
  voice_name: VoiceName;
  auto_speak: boolean;
}

export interface ModelInfo {
  id: string;
  name: string;
  description: string;
}

export interface AttachmentMeta {
  document_id: string;
  filename: string;
  mime_type?: string;
}

export type MessageRole = "user" | "assistant" | "system";
export type MessageFeedback = "up" | "down" | null;

export interface Message {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  model?: string | null;
  feedback?: MessageFeedback;
  attachments_meta?: AttachmentMeta[] | null;
  created_at: string;
  isStreaming?: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  model: string;
  system_prompt_override?: string | null;
  is_pinned: boolean;
  created_at: string;
  updated_at: string;
  last_message_preview?: string | null;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface DocumentItem {
  id: string;
  conversation_id?: string | null;
  filename: string;
  mime_type: string;
  file_size: number;
  status: "processing" | "ready" | "failed";
  chunk_count: number;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token?: string;
  token_type: string;
  user: User;
}
