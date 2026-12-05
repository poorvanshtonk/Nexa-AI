import React from 'react';
import '../styles/TypingIndicator.css';

const TypingIndicator: React.FC = () => (
  <div className="message nexa typing-message">
    <div className="message-body">
      <span className="message-author">Nexa</span>
      <div className="typing-indicator" aria-label="Nexa is typing">
        <span className="dot" />
        <span className="dot" />
        <span className="dot" />
      </div>
    </div>
  </div>
);

export default TypingIndicator;
