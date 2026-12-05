import React, { useState } from 'react';
import ContentCopyRoundedIcon from '@mui/icons-material/ContentCopyRounded';
import CheckRoundedIcon from '@mui/icons-material/CheckRounded';
import '../styles/ChatMessage.css';

interface ChatMessageProps {
  sender: 'user' | 'nexa';
  text: string;
  timestamp: string;
}

// Built-in Markdown Formatter Component
const FormattedMessage: React.FC<{ text: string }> = ({ text }) => {
  const lines = text.split('\n');
  const elements: React.ReactNode[] = [];
  let inCodeBlock = false;
  let codeBuffer: string[] = [];
  let codeLang = '';
  let listBuffer: string[] = [];

  const flushList = (keyPrefix: string) => {
    if (listBuffer.length > 0) {
      elements.push(
        <ul key={`${keyPrefix}-list`} className="markdown-ul">
          {listBuffer.map((item, idx) => (
            <li key={idx} className="markdown-li">
              {renderInline(item)}
            </li>
          ))}
        </ul>
      );
      listBuffer = [];
    }
  };

  const renderInline = (str: string): React.ReactNode => {
    // Bold: **text**
    const parts = str.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((part, i) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={i}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return <code key={i} className="inline-code">{part.slice(1, -1)}</code>;
      }
      return part;
    });
  };

  lines.forEach((line, index) => {
    // Code block toggle: ```
    if (line.trim().startsWith('```')) {
      flushList(`pre-code-${index}`);
      if (inCodeBlock) {
        // End of code block
        const codeContent = codeBuffer.join('\n');
        elements.push(
          <div key={`codeblock-${index}`} className="code-block-container">
            <div className="code-block-header">
              <span>{codeLang || 'code'}</span>
              <button
                type="button"
                className="code-copy-btn"
                onClick={() => void navigator.clipboard.writeText(codeContent)}
              >
                Copy
              </button>
            </div>
            <pre className="code-block">
              <code>{codeContent}</code>
            </pre>
          </div>
        );
        codeBuffer = [];
        codeLang = '';
        inCodeBlock = false;
      } else {
        inCodeBlock = true;
        codeLang = line.trim().slice(3).trim();
      }
      return;
    }

    if (inCodeBlock) {
      codeBuffer.push(line);
      return;
    }

    // List item
    if (line.trim().startsWith('- ') || line.trim().startsWith('* ')) {
      listBuffer.push(line.trim().slice(2));
      return;
    }
    flushList(`list-${index}`);

    // Headers
    if (line.startsWith('### ')) {
      elements.push(<h3 key={index} className="markdown-h3">{renderInline(line.slice(4))}</h3>);
      return;
    }
    if (line.startsWith('## ')) {
      elements.push(<h2 key={index} className="markdown-h2">{renderInline(line.slice(3))}</h2>);
      return;
    }
    if (line.startsWith('# ')) {
      elements.push(<h1 key={index} className="markdown-h1">{renderInline(line.slice(2))}</h1>);
      return;
    }

    // Empty lines
    if (!line.trim()) {
      elements.push(<div key={`empty-${index}`} className="paragraph-spacer" />);
      return;
    }

    // Normal paragraph
    elements.push(
      <p key={index} className="markdown-p">
        {renderInline(line)}
      </p>
    );
  });

  flushList('final-list');

  return <div className="formatted-content">{elements}</div>;
};

const ChatMessage: React.FC<ChatMessageProps> = ({ sender, text, timestamp }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback
    }
  };

  const formattedTime = (() => {
    if (!timestamp) return 'Just now';
    const d = new Date(timestamp);
    return isNaN(d.getTime()) ? 'Just now' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  })();

  return (
    <div className={`message ${sender}`}>
      <div className="message-body">
        <span className="message-author">{sender === 'nexa' ? 'Nexa' : 'You'}</span>
        <FormattedMessage text={text} />
        <div className="message-footer">
          <span className="message-time">{formattedTime}</span>
          <button
            type="button"
            className="copy-btn"
            onClick={handleCopy}
            title={copied ? 'Copied' : 'Copy message'}
            aria-label="Copy message"
          >
            {copied ? (
              <>
                <CheckRoundedIcon style={{ fontSize: 13 }} />
                <span>Copied</span>
              </>
            ) : (
              <>
                <ContentCopyRoundedIcon style={{ fontSize: 13 }} />
                <span>Copy</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
};

export default ChatMessage;
