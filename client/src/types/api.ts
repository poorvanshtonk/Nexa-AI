export interface ApiError {
  message: string;
  code?: string;
  details?: unknown;
}

export interface ApiEnvelope<T = unknown> {
  success: boolean;
  data?: T;
  message?: string;
  error?: ApiError;
  reply?: string;
  [key: string]: unknown;
}

export interface ConversationSummary {
  conversation_id: string;
  user_id: string;
  model_id: string | null;
  model_name?: string | null;
  title: string;
  is_archived: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface ModelInfo {
  model_id: string | null;
  provider: string;
  name: string;
  model_name?: string;
  model_version?: string;
  configuration?: Record<string, unknown>;
}

export interface ModelsData {
  models: ModelInfo[];
  default: string;
  ollama_reachable: boolean;
}

export interface ToolCallDto {
  name: string;
  display_name: string;
  arguments: Record<string, unknown>;
  output: string;
  status: string;
}

export interface ChatMessageDto {
  message_id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system' | 'tool' | string;
  sender?: 'user' | 'nexa';
  content: string;
  text?: string;
  message_order?: number | null;
  created_at?: string | null;
  timestamp?: string | null;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessageDto[];
}

export interface ChatApiResponse extends ApiEnvelope {
  reply: string;
  conversation_id: string;
  conversation: ConversationSummary;
  user_message: ChatMessageDto;
  assistant_message: ChatMessageDto;
  source: 'tool' | 'agent' | 'ollama' | string;
  model?: string;
  model_fallback?: boolean;
  tool_calls?: ToolCallDto[];
  created_conversation: boolean;
}

export interface ProfileData {
  user_id: string;
  name: string;
  email?: string | null;
  city: string;
  preferences: Record<string, string>;
  created_at: string | null;
  updated_at: string | null;
}

export interface PreferencesData {
  user_id: string;
  preferences: Record<string, string>;
}

export interface AuthResponseData {
  token: string;
  user: ProfileData;
}

export interface LocationData {
  city: string;
  label: string;
  latitude: string | null;
  longitude: string | null;
  source: string;
  detected_at: string | null;
}
