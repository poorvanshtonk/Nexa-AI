import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Header from './components/Header';
import Sidebar from './components/Sidebar';
import ChatWindow from './components/ChatWindow';
import ChatInput from './components/ChatInput';
import AuthModal from './components/AuthModal';
import ProfileModal from './components/ProfileModal';
import SettingsModal from './components/SettingsModal';
import VoiceOverlay from './components/VoiceOverlay';
import type { Message } from './types/message';
import type { ConversationSummary, LocationData, ModelInfo, ProfileData } from './types/api';
import {
  ApiClientError,
  UNAUTHORIZED_EVENT,
  createConversation,
  deleteConversation,
  detectLocation,
  detectLocationInBrowser,
  getConversation,
  getCurrentUser,
  getLocation,
  getModels,
  getPreferences,
  getStoredToken,
  listConversations,
  logoutUser,
  renameConversation,
  sendChatMessage,
  setConversationArchived,
  setConversationModel,
  updatePreferences,
} from './api';
import { makePendingUserMessage, mapDtoToMessage } from './utils/chat';
import { useVoiceAssistant } from './voice/useVoiceAssistant';
import { stopNativeWake } from './voice/pollingWakeDetector';
import { getVoiceMessageIds, rememberVoiceMessageIds } from './voice/voiceMessages';
import './ModernUI.css';

const THEME_STORAGE_KEY = 'nexa-theme';
const MODEL_STORAGE_KEY = 'nexa-model';

const getInitialTheme = (): 'dark' | 'light' => {
  const saved = localStorage.getItem(THEME_STORAGE_KEY);
  return saved === 'light' ? 'light' : 'dark';
};

const getInitialSidebarOpen = (): boolean =>
  typeof window === 'undefined' || window.innerWidth > 860;

const App: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null);
  const [isTyping, setIsTyping] = useState(false);
  const [isLoadingConversations, setIsLoadingConversations] = useState(true);
  const [isLoadingMessages, setIsLoadingMessages] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSidebarOpen, setIsSidebarOpen] = useState(getInitialSidebarOpen);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>(getInitialTheme);
  const [authUser, setAuthUser] = useState<ProfileData | null>(null);
  const [isAuthChecking, setIsAuthChecking] = useState(true);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>(
    () => localStorage.getItem(MODEL_STORAGE_KEY) || ''
  );
  const [location, setLocation] = useState<LocationData | null>(null);
  const [isDetectingLocation, setIsDetectingLocation] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [wakePhrase, setWakePhrase] = useState('hey nexa');
  const [voiceMessageIds, setVoiceMessageIds] = useState<Set<string>>(getVoiceMessageIds);

  const sendMessageRef = useRef<(text: string, options?: { voice?: boolean }) => void>(() => {});
  const speakRef = useRef<(text: string) => void>(() => {});
  const cancelVoiceRef = useRef<() => void>(() => {});

  const persistTheme = useCallback(async (nextTheme: 'dark' | 'light') => {
    localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    try {
      await updatePreferences({ theme: nextTheme });
    } catch {
      // Non-fatal: local theme still applied
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark';
      void persistTheme(next);
      return next;
    });
  }, [persistTheme]);

  const changeVoiceEnabled = useCallback(async (enabled: boolean) => {
    setVoiceEnabled(enabled);
    try {
      await updatePreferences({ voice_enabled: enabled ? 'true' : 'false' });
    } catch {
      // Keep the local setting even if preferences cannot be saved
    }
  }, []);

  const changeWakePhrase = useCallback(async (phrase: string) => {
    setWakePhrase(phrase);
    try {
      await updatePreferences({ wake_phrase: phrase });
    } catch {
      // Keep the local setting even if preferences cannot be saved
    }
  }, []);

  const loadModels = useCallback(async () => {
    try {
      const data = await getModels();
      setModels(data.models || []);
      const stored = localStorage.getItem(MODEL_STORAGE_KEY);
      const available = data.models || [];
      const next = stored && available.some((m) => m.name === stored)
        ? stored
        : data.default || available[0]?.name || '';
      setSelectedModel(next);
      if (next) localStorage.setItem(MODEL_STORAGE_KEY, next);
    } catch {
      // Model picker degrades to the configured default.
    }
  }, []);

  const loadConversationMessages = useCallback(async (conversationId: string) => {
    setIsLoadingMessages(true);
    setError(null);
    try {
      const detail = await getConversation(conversationId);
      setMessages((detail.messages || []).map((dto) => mapDtoToMessage(dto, voiceMessageIds)));
      setConversations((prev) => prev.map((c) => (c.conversation_id === detail.conversation_id ? { ...c, ...detail } : c)));
      if (detail.model_name) {
        setSelectedModel(detail.model_name);
        localStorage.setItem(MODEL_STORAGE_KEY, detail.model_name);
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to load conversation messages.';
      setError(message);
      setMessages([]);
    } finally {
      setIsLoadingMessages(false);
    }
  }, [voiceMessageIds]);

  const refreshConversations = useCallback(async (preferredConversationId?: string | null) => {
    setIsLoadingConversations(true);
    try {
      const list = await listConversations(true);
      setConversations(list);
      const preferred = preferredConversationId ?? currentConversationId;
      if (preferred && list.some((c) => c.conversation_id === preferred)) {
        setCurrentConversationId(preferred);
        await loadConversationMessages(preferred);
      } else if (list.length > 0) {
        const nextId = list[0].conversation_id;
        setCurrentConversationId(nextId);
        await loadConversationMessages(nextId);
      } else {
        setCurrentConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to load conversations.';
      setError(message);
      setConversations([]);
      setCurrentConversationId(null);
      setMessages([]);
    } finally {
      setIsLoadingConversations(false);
    }
  }, [currentConversationId, loadConversationMessages]);

  const loadWorkspace = useCallback(async () => {
    try {
      const prefsResp = await getPreferences();
      const prefs = prefsResp.preferences ?? {};
      setVoiceEnabled(prefs.voice_enabled !== 'false');
      if (prefs.wake_phrase) setWakePhrase(prefs.wake_phrase);
      const savedTheme = prefs.theme;
      if (savedTheme === 'light' || savedTheme === 'dark') {
        setTheme(savedTheme);
        localStorage.setItem(THEME_STORAGE_KEY, savedTheme);
      }
    } catch {
      // Keep local/default theme if preferences cannot be loaded
    }
    try {
      setLocation(await getLocation());
    } catch {
      // Location stays unset until detected
    }
    await loadModels();
    await refreshConversations(null);
  }, [loadModels, refreshConversations]);

  const detectCurrentLocation = useCallback(async () => {
    if (!navigator.geolocation) {
      setLocationError('Location is not available in this browser.');
      return;
    }
    setIsDetectingLocation(true);
    setLocationError(null);
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: false,
          timeout: 10000,
          maximumAge: 300000,
        });
      });
      let data: LocationData;
      try {
        data = await detectLocation(position.coords.latitude, position.coords.longitude);
      } catch {
        // Backend may predate /location; resolve and persist through profile APIs.
        data = await detectLocationInBrowser(position.coords.latitude, position.coords.longitude);
      }
      setLocation(data);
      setAuthUser((prev) => (prev ? { ...prev, city: data.city } : prev));
    } catch (err) {
      const message = (err as { message?: string })?.message;
      setLocationError(message || 'Could not detect your location.');
    } finally {
      setIsDetectingLocation(false);
    }
  }, []);

  const handleUnauthorized = useCallback(() => {
    setAuthUser(null);
    setConversations([]);
    setMessages([]);
    setCurrentConversationId(null);
    setIsAuthModalOpen(true);
    setIsLoadingConversations(false);
    setLocation(null);
    setLocationError(null);
  }, []);

  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, [handleUnauthorized]);

  // On small screens the sidebar is an overlay: keep the conversation visible
  // when the window shrinks past the breakpoint.
  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth <= 860) setIsSidebarOpen(false);
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // Re-sync history when the user returns to the tab (e.g. after another
  // device or a backend restart created conversations).
  useEffect(() => {
    if (!authUser) return;
    const handleVisibility = () => {
      if (document.visibilityState === 'visible') void refreshConversations();
    };
    document.addEventListener('visibilitychange', handleVisibility);
    return () => document.removeEventListener('visibilitychange', handleVisibility);
  }, [authUser, refreshConversations]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      if (!getStoredToken()) {
        if (!cancelled) {
          setIsAuthChecking(false);
          setIsAuthModalOpen(true);
        }
        return;
      }
      try {
        const user = await getCurrentUser();
        if (cancelled) return;
        setAuthUser(user);
        setLocation((prev) => prev ?? (user.city
          ? { city: user.city, label: user.city, latitude: null, longitude: null, source: 'profile', detected_at: null }
          : null));
        await loadWorkspace();
        void detectCurrentLocation();
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          logoutUser();
        }
        setAuthUser(null);
        setIsAuthModalOpen(true);
      } finally {
        if (!cancelled) setIsAuthChecking(false);
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleAuthSuccess = useCallback((user: ProfileData) => {
    setAuthUser(user);
    setLocation((prev) => prev ?? (user.city
      ? { city: user.city, label: user.city, latitude: null, longitude: null, source: 'profile', detected_at: null }
      : null));
    setIsAuthModalOpen(false);
    setError(null);
    void loadWorkspace();
    void detectCurrentLocation();
  }, [loadWorkspace, detectCurrentLocation]);

  const handleLogout = useCallback(() => {
    stopNativeWake();
    logoutUser();
    handleUnauthorized();
  }, [handleUnauthorized]);

  const handleSelectConversation = useCallback(async (conversationId: string) => {
    setCurrentConversationId(conversationId);
    await loadConversationMessages(conversationId);
    if (window.innerWidth <= 860) setIsSidebarOpen(false);
  }, [loadConversationMessages]);

  const handleCreateConversation = useCallback(async () => {
    try {
      const created = await createConversation('New conversation', selectedModel || undefined);
      setConversations((prev) => [created, ...prev.filter((c) => c.conversation_id !== created.conversation_id)]);
      setCurrentConversationId(created.conversation_id);
      setMessages([]);
      setError(null);
      if (window.innerWidth <= 860) setIsSidebarOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create conversation.');
    }
  }, [selectedModel]);

  const handleModelChange = useCallback(async (model: string) => {
    setSelectedModel(model);
    localStorage.setItem(MODEL_STORAGE_KEY, model);
    if (!currentConversationId) return;
    try {
      const updated = await setConversationModel(currentConversationId, model);
      setConversations((prev) => prev.map((c) => (
        c.conversation_id === currentConversationId ? { ...c, ...updated } : c
      )));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to switch model.');
    }
  }, [currentConversationId]);

  const sendMessage = useCallback(async (msg: string, options?: { voice?: boolean }) => {
    const trimmed = msg.trim();
    if (!trimmed || isTyping) return;

    const fromVoice = options?.voice === true;
    const pending = makePendingUserMessage(trimmed, fromVoice);
    setMessages((prev) => [...prev, pending]);
    setIsTyping(true);
    setError(null);

    try {
      const response = await sendChatMessage(trimmed, currentConversationId, selectedModel || undefined);
      const convId = response.conversation_id;

      const voiceIds = fromVoice
        ? rememberVoiceMessageIds([
            ...(response.user_message ? [response.user_message.message_id] : []),
            ...(response.assistant_message ? [response.assistant_message.message_id] : []),
          ])
        : voiceMessageIds;
      if (fromVoice) setVoiceMessageIds(voiceIds);

      setCurrentConversationId(convId);
      if (response.model) {
        setSelectedModel(response.model);
        localStorage.setItem(MODEL_STORAGE_KEY, response.model);
      }

      setMessages((prev) => {
        const withoutPending = prev.filter((m) => m.id !== pending.id);
        const next = [...withoutPending];
        if (response.user_message) next.push(mapDtoToMessage(response.user_message, voiceIds));
        if (response.assistant_message) next.push(mapDtoToMessage(response.assistant_message, voiceIds));
        else {
          next.push({
            id: `assistant-fallback-${Date.now()}`,
            sender: 'nexa',
            text: response.reply ?? 'No reply received.',
            timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
            voice: fromVoice,
          });
        }
        return next;
      });

      setConversations((prev) => {
        const updated = response.conversation;
        const existing = prev.find((c) => c.conversation_id === convId);
        const merged = existing ? { ...existing, ...updated } : updated;
        const rest = prev.filter((c) => c.conversation_id !== convId);
        return [merged, ...rest];
      });

      if (fromVoice && response.reply) {
        speakRef.current(response.reply);
      } else if (fromVoice) {
        cancelVoiceRef.current();
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to reach the chatbot server right now.';
      setError(message);
      setMessages((prev) => prev.filter((m) => m.id !== pending.id));
      if (fromVoice) cancelVoiceRef.current();
    } finally {
      setIsTyping(false);
    }
  }, [currentConversationId, isTyping, selectedModel, voiceMessageIds]);

  const voice = useVoiceAssistant({
    enabled: voiceEnabled && !!authUser,
    wakePhrase,
    onCommand: (text) => sendMessageRef.current(text, { voice: true }),
  });

  useEffect(() => {
    sendMessageRef.current = sendMessage;
  }, [sendMessage]);

  useEffect(() => {
    speakRef.current = voice.speak;
    cancelVoiceRef.current = voice.cancelToIdle;
  }, [voice.speak, voice.cancelToIdle]);

  // Release the native system mic immediately if the user closes or leaves the tab.
  useEffect(() => {
    const handleUnload = () => stopNativeWake(true);
    window.addEventListener('pagehide', handleUnload);
    window.addEventListener('beforeunload', handleUnload);
    return () => {
      window.removeEventListener('pagehide', handleUnload);
      window.removeEventListener('beforeunload', handleUnload);
    };
  }, []);

  const { error: voiceError, clearError: clearVoiceError } = voice;

  // Auto-dismiss transient error toasts so stale notices never get stuck on screen.
  useEffect(() => {
    if (!error && !voiceError) return;
    const timer = window.setTimeout(() => {
      if (error) setError(null);
      if (voiceError) clearVoiceError();
    }, 5500);
    return () => window.clearTimeout(timer);
  }, [error, voiceError, clearVoiceError]);

  const handleRenameConversation = useCallback(async (conversationId: string, title: string) => {
    const trimmed = title.trim();
    if (!trimmed) return;
    try {
      const updated = await renameConversation(conversationId, trimmed);
      setConversations((prev) => prev.map((c) => (c.conversation_id === conversationId ? { ...c, ...updated } : c)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to rename conversation.');
    }
  }, []);

  const handleArchiveConversation = useCallback(async (conversationId: string, archived: boolean) => {
    try {
      const updated = await setConversationArchived(conversationId, archived);
      setConversations((prev) => prev.map((c) => (c.conversation_id === conversationId ? { ...c, ...updated } : c)));
      if (archived && currentConversationId === conversationId) {
        setCurrentConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update conversation archive state.');
    }
  }, [currentConversationId]);

  const handleDeleteConversation = useCallback(async (conversationId: string) => {
    try {
      await deleteConversation(conversationId);
      setConversations((prev) => prev.filter((c) => c.conversation_id !== conversationId));
      if (currentConversationId === conversationId) {
        setCurrentConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete conversation.');
    }
  }, [currentConversationId]);

  const selectedConversation = useMemo(
    () => conversations.find((c) => c.conversation_id === currentConversationId) ?? null,
    [conversations, currentConversationId]
  );

  if (isAuthChecking) {
    return (
      <div className={`nexa-root ${theme}-theme`}>
        <div className="nexa-auth-loading">Connecting to Nexa...</div>
      </div>
    );
  }

  return (
    <div className={`nexa-root ${theme}-theme`}>
      {isAuthModalOpen && (
        <AuthModal
          dismissible={authUser !== null}
          onClose={() => setIsAuthModalOpen(false)}
          onSuccess={handleAuthSuccess}
        />
      )}

      <Sidebar
        isOpen={isSidebarOpen}
        conversations={conversations}
        currentConversationId={currentConversationId}
        isLoading={isLoadingConversations}
        onSelectConversation={(id) => void handleSelectConversation(id)}
        onDeleteConversation={(id) => void handleDeleteConversation(id)}
        onRenameConversation={(id, title) => void handleRenameConversation(id, title)}
        onArchiveConversation={(id, archived) => void handleArchiveConversation(id, archived)}
        onOpenProfile={() => setIsProfileOpen(true)}
        onOpenSettings={() => setIsSettingsOpen(true)}
        onLogout={handleLogout}
        onClose={() => setIsSidebarOpen(false)}
        onCreateConversation={() => void handleCreateConversation()}
      />

      {isProfileOpen && <ProfileModal onClose={() => setIsProfileOpen(false)} />}

      {isSettingsOpen && (
        <SettingsModal
          theme={theme}
          onToggleTheme={toggleTheme}
          onClose={() => setIsSettingsOpen(false)}
          location={location}
          isDetecting={isDetectingLocation}
          locationError={locationError}
          onDetectLocation={() => void detectCurrentLocation()}
          voiceEnabled={voiceEnabled}
          wakePhrase={wakePhrase}
          onVoiceEnabledChange={(enabled) => void changeVoiceEnabled(enabled)}
          onWakePhraseChange={(phrase) => void changeWakePhrase(phrase)}
        />
      )}

      {isSidebarOpen && (
        <div
          className="sidebar-scrim"
          onClick={() => setIsSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <VoiceOverlay
        status={voice.status}
        onCancel={voice.toggleManual}
        promptTap={voice.awaitingGesture}
        wakePhrase={wakePhrase}
      />

      <main className="nexa-main">
        <Header
          isTyping={isTyping}
          isSidebarOpen={isSidebarOpen}
          onMenuClick={() => setIsSidebarOpen(!isSidebarOpen)}
          conversationTitle={selectedConversation?.title}
          theme={theme}
          onToggleTheme={toggleTheme}
          models={models}
          selectedModel={selectedModel}
          locationLabel={location?.label || ''}
          onModelChange={(model) => void handleModelChange(model)}
          voiceStatus={voice.status}
          voiceEnabled={voiceEnabled && !!authUser}
          onVoiceToggle={voice.toggleManual}
          wakePhrase={wakePhrase}
        />

        <section className="nexa-chat-area" aria-label="Nexa AI conversation">
          <ChatWindow
            messages={messages}
            isTyping={isTyping && (voice.status === 'off' || voice.status === 'wake')}
            isLoading={isLoadingMessages}
            onPromptClick={(p) => void sendMessage(p)}
          />
          <ChatInput onSend={(m) => void sendMessage(m)} disabled={isTyping} />
        </section>

        {(error || voiceError || (voice.wakeNeedsGesture && voiceEnabled && !!authUser)) && (
          <div
            className="nexa-error-toast"
            role="status"
            onClick={() => {
              if (voice.wakeNeedsGesture) {
                voice.armFromGesture();
              } else {
                setError(null);
                clearVoiceError();
              }
            }}
            title={voice.wakeNeedsGesture ? 'Click to enable wake listening' : 'Click to dismiss'}
          >
            {error || voiceError || `Click anywhere to activate “${wakePhrase}” hands-free listening`}
          </div>
        )}
      </main>
    </div>
  );
};

export default App;
