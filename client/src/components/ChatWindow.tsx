import React, { useEffect, useRef } from 'react';
import ArrowForwardRoundedIcon from '@mui/icons-material/ArrowForwardRounded';
import ChatMessage from './ChatMessage';
import TypingIndicator from './TypingIndicator';
import '../styles/ChatWindow.css';
import type { Message } from '../types/message';

interface ChatWindowProps {
  messages: Message[];
  isTyping: boolean;
  isLoading?: boolean;
  onPromptClick?: (prompt: string) => void;
}

const SUGGESTED_PROMPTS = [
  { label: 'What time is it?', prompt: 'What is the current date and time?' },
  { label: 'Weather right now', prompt: 'What is the current weather in Mumbai?' },
  { label: 'Catch me up on AI news', prompt: 'What are the latest AI news and breakthroughs this week?' },
];

const ChatWindow: React.FC<ChatWindowProps> = ({
  messages,
  isTyping,
  isLoading = false,
  onPromptClick,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const visibleMessages = messages.filter((message) => !message.voice);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [messages, isTyping, isLoading]);

  return (
    <div className="chat-window">
      <div className="chat-messages" ref={containerRef}>
        {visibleMessages.length === 0 && !isLoading && (
          <div className="empty-state">
            <div className="empty-inner">
              <div className="empty-mark" aria-hidden="true">N</div>
              <h1 className="empty-title">Good to see you.</h1>
              <p className="empty-subtitle">
                Ask anything. Nexa uses your local models and live tools when they help.
              </p>
              <div className="empty-prompts">
                {SUGGESTED_PROMPTS.map((item) => (
                  <button
                    key={item.label}
                    type="button"
                    className="empty-prompt"
                    onClick={() => onPromptClick?.(item.prompt)}
                  >
                    <span>{item.label}</span>
                    <ArrowForwardRoundedIcon style={{ fontSize: 15 }} />
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {isLoading && visibleMessages.length === 0 && (
          <div className="empty-state">
            <p className="empty-subtitle">Restoring your conversations…</p>
          </div>
        )}

        {visibleMessages.map((msg) => (
          <ChatMessage
            key={msg.id}
            sender={msg.sender}
            text={msg.text}
            timestamp={msg.timestamp}
          />
        ))}

        {isTyping && <TypingIndicator />}
      </div>
    </div>
  );
};

export default ChatWindow;
