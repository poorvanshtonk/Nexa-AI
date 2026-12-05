import type { ChatMessageDto } from '../types/api';
import type { Message } from '../types/message';

export function formatMessageTimestamp(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export function mapDtoToMessage(dto: ChatMessageDto, voiceIds?: Set<string>): Message {
  const sender: 'user' | 'nexa' = dto.role === 'user' ? 'user' : 'nexa';
  const iso = dto.created_at ?? dto.timestamp ?? null;
  return {
    id: dto.message_id,
    sender,
    text: dto.content ?? dto.text ?? '',
    timestamp: formatMessageTimestamp(iso),
    role: dto.role,
    createdAt: iso,
    voice: voiceIds?.has(dto.message_id) ?? false,
  };
}

export function makePendingUserMessage(text: string, voice = false): Message {
  return {
    id: `pending-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    sender: 'user',
    text,
    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    role: 'user',
    pending: true,
    voice,
  };
}
