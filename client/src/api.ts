import type {
  ApiEnvelope,
  AuthResponseData,
  ChatApiResponse,
  ConversationDetail,
  ConversationSummary,
  LocationData,
  ModelsData,
  PreferencesData,
  ProfileData,
} from './types/api';

const API_BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';
const AUTH_TOKEN_KEY = 'nexa-auth-token';
export const UNAUTHORIZED_EVENT = 'nexa:unauthorized';

export function getStoredToken(): string | null {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(AUTH_TOKEN_KEY, token);
  } else {
    localStorage.removeItem(AUTH_TOKEN_KEY);
  }
}

export class ApiClientError extends Error {
  status: number;
  code?: string;
  details?: unknown;

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(init?.headers as Record<string, string> | undefined ?? {}),
  };

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  let payload: unknown = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    payload = await response.json().catch(() => null);
  } else {
    const text = await response.text().catch(() => '');
    payload = text ? { message: text } : null;
  }

  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) {
      setStoredToken(null);
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    const obj = (payload ?? {}) as Record<string, unknown>;
    const errObj = (obj.error ?? {}) as Record<string, unknown>;
    const message =
      (typeof errObj.message === 'string' && errObj.message) ||
      (typeof obj.message === 'string' && obj.message) ||
      (typeof obj.reply === 'string' && obj.reply) ||
      `Request failed with status ${response.status}`;
    throw new ApiClientError(
      message,
      response.status,
      typeof errObj.code === 'string' ? errObj.code : undefined,
      errObj.details
    );
  }

  return payload as T;
}

function unwrapData<T>(payload: ApiEnvelope<T> | T): T {
  if (payload && typeof payload === 'object' && 'success' in (payload as object)) {
    const env = payload as ApiEnvelope<T>;
    if (env.data !== undefined) return env.data;
  }
  return payload as T;
}

/* Authentication APIs */
export async function registerUser(data: {
  name: string;
  email: string;
  password: string;
  city?: string;
}): Promise<AuthResponseData> {
  const payload = await request<ApiEnvelope<AuthResponseData>>('/auth/register', {
    method: 'POST',
    body: JSON.stringify(data),
  });
  const result = unwrapData(payload);
  setStoredToken(result.token);
  return result;
}

export async function loginUser(data: {
  email: string;
  password: string;
}): Promise<AuthResponseData> {
  const payload = await request<ApiEnvelope<AuthResponseData>>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(data),
  });
  const result = unwrapData(payload);
  setStoredToken(result.token);
  return result;
}

export async function getCurrentUser(): Promise<ProfileData> {
  const payload = await request<ApiEnvelope<ProfileData>>('/auth/me');
  return unwrapData(payload);
}

export function logoutUser(): void {
  setStoredToken(null);
}

/* Model catalog */
export async function getModels(): Promise<ModelsData> {
  const payload = await request<ApiEnvelope<ModelsData>>('/models');
  return unwrapData(payload);
}

/* Location APIs */
export async function getLocation(): Promise<LocationData> {
  const payload = await request<ApiEnvelope<LocationData>>('/location');
  return unwrapData(payload);
}

export async function detectLocation(latitude: number, longitude: number): Promise<LocationData> {
  const payload = await request<ApiEnvelope<LocationData>>('/location', {
    method: 'POST',
    body: JSON.stringify({ latitude, longitude }),
  });
  return unwrapData(payload);
}

/* Fallback for deployments whose backend predates /location: resolve in the
 * browser, then persist through the existing profile and preferences APIs. */
export async function detectLocationInBrowser(
  latitude: number,
  longitude: number,
): Promise<LocationData> {
  const url =
    'https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=10' +
    `&addressdetails=1&lat=${encodeURIComponent(latitude)}&lon=${encodeURIComponent(longitude)}`;
  const response = await fetch(url, { headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error('Could not resolve your location right now.');
  const data = (await response.json()) as {
    display_name?: string;
    address?: Record<string, string>;
  };
  const address = data.address ?? {};
  const city =
    address.city || address.town || address.village || address.county ||
    (data.display_name || '').split(',')[0].trim();
  if (!city) throw new Error('Could not resolve your location right now.');

  const label = [city, address.state, address.country].filter(Boolean).join(', ');
  const result: LocationData = {
    city,
    label,
    latitude: latitude.toFixed(6),
    longitude: longitude.toFixed(6),
    source: 'nominatim',
    detected_at: new Date().toISOString(),
  };
  await updateProfile({ city });
  await updatePreferences({
    location_city: city,
    location_label: label,
    location_lat: result.latitude ?? '',
    location_lon: result.longitude ?? '',
    location_source: 'nominatim',
    location_detected_at: result.detected_at ?? '',
  });
  return result;
}

/* Conversation APIs */
export async function listConversations(includeArchived = true): Promise<ConversationSummary[]> {
  const qs = includeArchived ? '' : '?include_archived=false';
  const payload = await request<ApiEnvelope<ConversationSummary[]>>(`/conversations${qs}`);
  return unwrapData(payload) ?? [];
}

export async function createConversation(title?: string, model?: string): Promise<ConversationSummary> {
  const payload = await request<ApiEnvelope<ConversationSummary>>('/conversations', {
    method: 'POST',
    body: JSON.stringify({ ...(title ? { title } : {}), ...(model ? { model } : {}) }),
  });
  return unwrapData(payload);
}

export async function getConversation(conversationId: string): Promise<ConversationDetail> {
  const payload = await request<ApiEnvelope<ConversationDetail>>(`/conversations/${conversationId}`);
  return unwrapData(payload);
}

export async function renameConversation(conversationId: string, title: string): Promise<ConversationSummary> {
  const payload = await request<ApiEnvelope<ConversationSummary>>(`/conversations/${conversationId}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });
  return unwrapData(payload);
}

export async function setConversationArchived(conversationId: string, archived: boolean): Promise<ConversationSummary> {
  const payload = await request<ApiEnvelope<ConversationSummary>>(`/conversations/${conversationId}/archive`, {
    method: 'POST',
    body: JSON.stringify({ archived }),
  });
  return unwrapData(payload);
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await request(`/conversations/${conversationId}`, { method: 'DELETE' });
}

export async function setConversationModel(conversationId: string, model: string): Promise<ConversationSummary> {
  const payload = await request<ApiEnvelope<ConversationSummary>>(`/conversations/${conversationId}`, {
    method: 'PATCH',
    body: JSON.stringify({ model }),
  });
  return unwrapData(payload);
}

export async function sendChatMessage(
  message: string,
  conversationId?: string | null,
  model?: string | null,
): Promise<ChatApiResponse> {
  return request<ChatApiResponse>('/chat', {
    method: 'POST',
    body: JSON.stringify({
      message,
      ...(conversationId ? { conversation_id: conversationId } : {}),
      ...(model ? { model } : {}),
    }),
  });
}

export async function getProfile(): Promise<ProfileData> {
  const payload = await request<ApiEnvelope<ProfileData>>('/profile');
  return unwrapData(payload);
}

export async function updateProfile(data: { name?: string; city?: string }): Promise<ProfileData> {
  const payload = await request<ApiEnvelope<ProfileData>>('/profile', {
    method: 'PUT',
    body: JSON.stringify(data),
  });
  return unwrapData(payload);
}

export async function getPreferences(): Promise<PreferencesData> {
  const payload = await request<ApiEnvelope<PreferencesData>>('/preferences');
  return unwrapData(payload);
}

export async function updatePreferences(preferences: Record<string, string>): Promise<PreferencesData> {
  const payload = await request<ApiEnvelope<PreferencesData>>('/preferences', {
    method: 'PUT',
    body: JSON.stringify({ preferences }),
  });
  return unwrapData(payload);
}

export { API_BASE_URL };
