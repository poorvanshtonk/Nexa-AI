import React, { useEffect, useMemo, useRef, useState } from 'react';
import AddRoundedIcon from '@mui/icons-material/AddRounded';
import ChatBubbleOutlineRoundedIcon from '@mui/icons-material/ChatBubbleOutlineRounded';
import PersonOutlineRoundedIcon from '@mui/icons-material/PersonOutlineRounded';
import SettingsOutlinedIcon from '@mui/icons-material/SettingsOutlined';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import MenuRoundedIcon from '@mui/icons-material/MenuRounded';
import MoreVertRoundedIcon from '@mui/icons-material/MoreVertRounded';
import ArchiveRoundedIcon from '@mui/icons-material/ArchiveRounded';
import DeleteOutlineRoundedIcon from '@mui/icons-material/DeleteOutlineRounded';
import DriveFileRenameOutlineRoundedIcon from '@mui/icons-material/DriveFileRenameOutlineRounded';
import UnarchiveRoundedIcon from '@mui/icons-material/UnarchiveRounded';
import LogoutRoundedIcon from '@mui/icons-material/LogoutRounded';
import type { ConversationSummary } from '../types/api';
import '../styles/Sidebar.css';

interface SidebarProps {
  isOpen: boolean;
  isLoading?: boolean;
  onClose: () => void;
  onCreateConversation: () => void;
  onOpenProfile: () => void;
  onOpenSettings: () => void;
  onLogout?: () => void;
  conversations: ConversationSummary[];
  currentConversationId: string | null;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onRenameConversation: (id: string, title: string) => void;
  onArchiveConversation: (id: string, archived: boolean) => void;
}

const Sidebar: React.FC<SidebarProps> = ({
  isOpen,
  isLoading = false,
  onClose,
  onCreateConversation,
  onOpenProfile,
  onOpenSettings,
  onLogout,
  conversations,
  currentConversationId,
  onSelectConversation,
  onDeleteConversation,
  onRenameConversation,
  onArchiveConversation,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [menuPos, setMenuPos] = useState<{ top: number; left: number } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setOpenMenuId(null);
      }
    };

    const handleScroll = () => {
      if (openMenuId !== null) setOpenMenuId(null);
    };

    document.addEventListener('mousedown', handleClickOutside);
    window.addEventListener('resize', handleScroll);

    const scrollContainer = document.querySelector('.chat-history-list');
    if (scrollContainer) scrollContainer.addEventListener('scroll', handleScroll);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('resize', handleScroll);
      if (scrollContainer) scrollContainer.removeEventListener('scroll', handleScroll);
    };
  }, [openMenuId]);

  const filteredHistory = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((chat) => (chat.title || '').toLowerCase().includes(q));
  }, [conversations, searchQuery]);

  const promptRename = (conversation: ConversationSummary) => {
    const next = window.prompt('Rename conversation', conversation.title || 'New conversation');
    if (next === null) return;
    const trimmed = next.trim();
    if (!trimmed) return;
    onRenameConversation(conversation.conversation_id, trimmed);
  };

  return (
    <aside className={isOpen ? 'sidebar is-open' : 'sidebar is-closed'} aria-label="Nexa navigation">
      <div className="sidebar-header">
        <div className="brand-lockup" aria-label="Nexa AI">
          <span className="brand-mark">N</span>
          <span className="brand-text">Nexa</span>
        </div>
        <button className="icon-button close-sidebar" type="button" aria-label="Close sidebar" onClick={onClose} title="Close Sidebar">
          <MenuRoundedIcon fontSize="small" />
        </button>
      </div>

      <button className="new-chat-btn" type="button" onClick={onCreateConversation}>
        <AddRoundedIcon fontSize="small" />
        New chat
      </button>

      <div className="sidebar-search">
        <SearchRoundedIcon fontSize="small" className="search-icon" />
        <input
          type="text"
          placeholder="Find chat..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
      </div>

      <nav className="sidebar-nav">
        <p className="nav-label">Chat History</p>
        <div className="chat-history-list">
          {isLoading && <p className="no-chats-msg">Loading conversations...</p>}
          {!isLoading && filteredHistory.map((chat) => (
            <div
              className={`chat-history-item ${chat.conversation_id === currentConversationId ? 'active' : ''}`}
              key={chat.conversation_id}
            >
              <button
                className="sidebar-btn chat-history-btn"
                type="button"
                onClick={() => onSelectConversation(chat.conversation_id)}
                title={chat.is_archived ? `${chat.title} (archived)` : chat.title}
              >
                <ChatBubbleOutlineRoundedIcon fontSize="small" />
                <span>
                  {chat.title || 'New conversation'}
                  {chat.is_archived ? ' (Archived)' : ''}
                </span>
              </button>

              <div className="chat-options-container">
                <button
                  className={`icon-button chat-options-trigger ${openMenuId === chat.conversation_id ? 'menu-open' : ''}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    if (openMenuId === chat.conversation_id) {
                      setOpenMenuId(null);
                    } else {
                      const rect = e.currentTarget.getBoundingClientRect();
                      setMenuPos({ top: rect.bottom + 4, left: rect.right - 170 });
                      setOpenMenuId(chat.conversation_id);
                    }
                  }}
                  aria-label="Chat options"
                >
                  <MoreVertRoundedIcon fontSize="small" />
                </button>
              </div>
            </div>
          ))}
          {!isLoading && filteredHistory.length === 0 && (
            <p className="no-chats-msg">
              {searchQuery.trim()
                ? 'No matching conversations.'
                : 'No conversations yet. Start a new chat.'}
            </p>
          )}
        </div>
      </nav>

      {openMenuId && menuPos && (() => {
        const selected = conversations.find((c) => c.conversation_id === openMenuId);
        if (!selected) return null;
        return (
          <div
            className="chat-options-menu"
            ref={menuRef}
            style={{ top: menuPos.top, left: menuPos.left }}
          >
            <button
              type="button"
              onClick={() => {
                promptRename(selected);
                setOpenMenuId(null);
              }}
            >
              <DriveFileRenameOutlineRoundedIcon fontSize="small" /> Rename
            </button>
            <button
              type="button"
              onClick={() => {
                onArchiveConversation(selected.conversation_id, !selected.is_archived);
                setOpenMenuId(null);
              }}
            >
              {selected.is_archived ? <UnarchiveRoundedIcon fontSize="small" /> : <ArchiveRoundedIcon fontSize="small" />}
              {selected.is_archived ? 'Unarchive' : 'Archive'}
            </button>
            <div className="menu-divider"></div>
            <button
              type="button"
              className="danger"
              onClick={() => {
                const ok = window.confirm('Delete this conversation? This cannot be undone.');
                if (ok) onDeleteConversation(selected.conversation_id);
                setOpenMenuId(null);
              }}
            >
              <DeleteOutlineRoundedIcon fontSize="small" /> Delete
            </button>
          </div>
        );
      })()}

      <nav className="sidebar-footer">
        <button className="sidebar-btn" onClick={onOpenSettings} type="button">
          <SettingsOutlinedIcon fontSize="small" />
          <span>Settings</span>
        </button>
        <button className="sidebar-btn" onClick={onOpenProfile} type="button">
          <PersonOutlineRoundedIcon fontSize="small" />
          <span>Account</span>
        </button>
        {onLogout && (
          <button className="sidebar-btn" onClick={onLogout} type="button">
            <LogoutRoundedIcon fontSize="small" />
            <span>Sign out</span>
          </button>
        )}
      </nav>
    </aside>
  );
};

export default Sidebar;
