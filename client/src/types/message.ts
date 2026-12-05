export interface Message {
  id: string;
  sender: 'user' | 'nexa';
  text: string;
  timestamp: string;
  role?: string;
  createdAt?: string | null;
  pending?: boolean;
  voice?: boolean;
}
