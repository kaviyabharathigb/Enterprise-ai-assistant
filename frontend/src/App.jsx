import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AgentView, AnalyticsView, ApprovalsView, IncidentView, MCPView, OverviewView, SettingsView } from "./OperationsViews";
import { API_BASE_URL, apiFetch } from "./api";

const navigation = [
  ["overview", "◫", "Overview"], ["assistant", "◉", "AI Assistant"],
  ["knowledge", "▤", "Knowledge Base"], ["incidents", "◈", "Incident Investigator"],
  ["agent", "✧", "Agent Workflows"], ["mcp", "⌘", "MCP Tools"],
  ["approvals", "✓", "Approvals"], ["analytics", "▥", "AI Analytics"], ["settings", "⚙", "Settings"],
];
const viewTitles = Object.fromEntries(navigation.map(([key, , title]) => [key, title]));

const suggestions = [
  {
    icon: "✦",
    title: "Explain something",
    prompt: "Explain how APIs work in simple terms.",
  },
  {
    icon: "⌘",
    title: "Write and improve",
    prompt: "Help me write a clear, professional project update.",
  },
  {
    icon: "⌕",
    title: "Solve a problem",
    prompt: "Help me break a complex task into manageable steps.",
  },
];

function SparkleMark() {
  return (
    <svg className="kaira-mark" viewBox="0 0 40 40" fill="none" aria-hidden="true">
      <path d="M12 8v24M14 20 27 9M14 20l13 11" stroke="currentColor" strokeWidth="3.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M31 5v7M27.5 8.5h7" stroke="#d9fff5" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}

function App() {
  const [messages, setMessages] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [activeView, setActiveView] = useState("overview");
  const [theme, setTheme] = useState(() => localStorage.getItem("kaira-theme") || "light");
  const [documents, setDocuments] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [knowledgeQuery, setKnowledgeQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [knowledgeMessage, setKnowledgeMessage] = useState("");
  const [draft, setDraft] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [authReady, setAuthReady] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [authUser, setAuthUser] = useState(null);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const textareaRef = useRef(null);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isLoading]);

  useEffect(() => { localStorage.setItem("kaira-theme", theme); }, [theme]);

  useEffect(() => {
    let active = true;
    async function checkSession() {
      try {
        const statusResponse = await fetch(`${API_BASE_URL}/api/v1/auth/status`);
        const statusData = await statusResponse.json();
        if (!active) return;
        setAuthRequired(Boolean(statusData.required));
        if (statusData.required && !sessionStorage.getItem("copilot_access_token")) return;
        const userResponse = await apiFetch(`${API_BASE_URL}/api/v1/auth/me`);
        if (!userResponse.ok) {
          sessionStorage.removeItem("copilot_access_token");
          return;
        }
        const user = await userResponse.json();
        if (active) setAuthUser(user);
      } catch {
        // Keep the shell usable while the API is offline; API backed views show their own errors.
      } finally {
        if (active) setAuthReady(true);
      }
    }
    checkSession();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (authUser) refreshConversations();
  }, [authUser]);

  useEffect(() => {
    if (activeView === "knowledge" && authUser) refreshDocuments();
  }, [activeView, authUser]);

  async function handleLogin(event) {
    event.preventDefault();
    setLoginLoading(true); setLoginError("");
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/auth/login`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: loginEmail, password: loginPassword }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Sign in failed.");
      sessionStorage.setItem("copilot_access_token", data.access_token);
      const userResponse = await apiFetch(`${API_BASE_URL}/api/v1/auth/me`);
      const user = await userResponse.json();
      setAuthUser(user); setLoginPassword("");
    } catch (requestError) { setLoginError(requestError.message || "Sign in failed."); }
    finally { setLoginLoading(false); }
  }

  function signOut() {
    sessionStorage.removeItem("copilot_access_token");
    setAuthUser(null); setMessages([]); setConversationId(null); setConversations([]);
  }

  async function refreshConversations() {
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/conversations?limit=30`);
      if (response.ok) setConversations(await response.json());
    } catch {
      // The backend may not be running while the UI is being explored.
    }
  }

  async function refreshDocuments() {
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/documents`);
      const data = await response.json().catch(() => []);
      if (!response.ok) throw new Error(data.detail || "Could not load documents.");
      setDocuments(data);
    } catch (requestError) {
      setKnowledgeMessage(requestError.message || "Could not load documents.");
    }
  }

  async function uploadDocument(event) {
    event.preventDefault();
    if (!selectedFile || isUploading) return;
    setIsUploading(true);
    setKnowledgeMessage("");
    const formData = new FormData();
    formData.append("file", selectedFile);
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/documents/upload`, {
        method: "POST",
        body: formData,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || `Upload failed (${response.status}).`);
      setSelectedFile(null);
      setKnowledgeMessage(`${data.filename} is indexed in the knowledge base.`);
      await refreshDocuments();
    } catch (requestError) {
      setKnowledgeMessage(requestError.message || "Upload failed.");
    } finally {
      setIsUploading(false);
    }
  }

  async function searchKnowledge(event) {
    event.preventDefault();
    if (!knowledgeQuery.trim() || isSearching) return;
    setIsSearching(true);
    setKnowledgeMessage("");
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/documents/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ query: knowledgeQuery, limit: 4 }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || `Search failed (${response.status}).`);
      setSearchResults(data.results || []);
    } catch (requestError) {
      setKnowledgeMessage(requestError.message || "Search failed.");
      setSearchResults([]);
    } finally {
      setIsSearching(false);
    }
  }

  async function removeDocument(id) {
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/documents/${id}`, { method: "DELETE" });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "Could not remove this document.");
      }
      setKnowledgeMessage("Document removed from the knowledge base.");
      await refreshDocuments();
    } catch (requestError) {
      setKnowledgeMessage(requestError.message || "Could not remove this document.");
    }
  }

  async function openConversation(id) {
    if (isLoading) return;
    setError("");
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/conversations/${id}`);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Could not open this conversation.");
      setConversationId(data.id);
      setActiveView("assistant");
      setMessages(data.messages.map((message) => ({
        id: message.id,
        role: message.role,
        text: message.content,
        sources: message.sources || [],
      })));
    } catch (requestError) {
      setError(requestError.message || "Could not open this conversation.");
    }
  }

  async function sendMessage(rawMessage) {
    const message = rawMessage.trim();
    if (!message || isLoading) return;

    setDraft("");
    setError("");
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", text: message },
    ]);
    setIsLoading(true);

    try {
      const response = await apiFetch(`${API_BASE_URL}/api/v1/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          message,
          ...(conversationId ? { conversation_id: conversationId } : {}),
        }),
      });
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || `Request failed (${response.status}).`);
      }

      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: data.reply,
          sources: data.sources || [],
        },
      ]);
      setConversationId(data.conversation_id);
      refreshConversations();
    } catch (requestError) {
      setError(
        requestError instanceof TypeError
          ? "Could not reach the API. Make sure the FastAPI server is running on port 8000."
          : requestError.message || "Something went wrong. Please try again.",
      );
    } finally {
      setIsLoading(false);
      textareaRef.current?.focus();
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    sendMessage(draft);
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage(draft);
    }
  }

  if (!authReady) return <main className="auth-shell"><div className="auth-card">Connecting to the workspace…</div></main>;
  if (authRequired && !authUser) return <main className="auth-shell"><section className="auth-card">
    <div className="welcome-mark"><SparkleMark /></div><div className="knowledge-eyebrow">KAIRA WORKSPACE</div><h1>Sign in to continue.</h1>
    <p>Use your workspace account to access conversations and operations tools.</p>
    {loginError && <div className="ops-notice error" role="alert">{loginError}</div>}
    <form className="ops-form" onSubmit={handleLogin}>
      <label>Email<input type="email" autoComplete="username" required value={loginEmail} onChange={(e) => setLoginEmail(e.target.value)} /></label>
      <label>Password<input type="password" autoComplete="current-password" required value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} /></label>
      <button className="primary-button" disabled={loginLoading}>{loginLoading ? "Signing in…" : "Sign in"}</button>
    </form>
  </section></main>;

  return (
    <main className="app-shell" data-theme={theme}>
      <aside className="sidebar">
        <a className="brand" href="#home" aria-label="KAIRA home">
          <span className="brand-icon"><SparkleMark /></span>
          <span className="brand-copy">
            <strong>KAIRA</strong>
            <small>INTELLIGENT WORKSPACE</small>
          </span>
        </a>

        <button
          className="new-chat-button"
          onClick={() => {
            setMessages([]);
            setConversationId(null);
            setActiveView("assistant");
            setError("");
            setDraft("");
          }}
        >
          <span aria-hidden="true">＋</span> New conversation
        </button>

        <div className="sidebar-section-label">YOUR WORKSPACE</div>
        <button className={`nav-item ${activeView === "assistant" ? "active" : ""}`} aria-current={activeView === "assistant" ? "page" : undefined} onClick={() => setActiveView("assistant")}>
          <span className="nav-icon" aria-hidden="true">◉</span>
          AI Assistant
        </button>
        <button className={`nav-item ${activeView === "knowledge" ? "active" : ""}`} aria-current={activeView === "knowledge" ? "page" : undefined} onClick={() => setActiveView("knowledge")}>
          <span className="nav-icon" aria-hidden="true">▤</span>
          Knowledge Base
        </button>
        {navigation.filter(([key]) => !["assistant", "knowledge"].includes(key)).map(([key, icon, title]) => (
          <button key={key} className={`nav-item ${activeView === key ? "active" : ""}`} aria-current={activeView === key ? "page" : undefined} onClick={() => setActiveView(key)} title={title}>
            <span className="nav-icon" aria-hidden="true">{icon}</span>{title}
          </button>
        ))}

        <div className="history-heading">RECENT CONVERSATIONS</div>
        <div className="history-list">
          {conversations.map((conversation) => (
            <button
              className={`history-item ${conversation.id === conversationId ? "selected" : ""}`}
              key={conversation.id}
              onClick={() => openConversation(conversation.id)}
              title={conversation.title}
            >
              <span aria-hidden="true">◌</span>
              <span>{conversation.title}</span>
            </button>
          ))}
          {conversations.length === 0 && <div className="history-empty">Your chats will appear here.</div>}
        </div>

        <div className="sidebar-spacer" />
        <div className="sidebar-footer">
          <span className="status-dot" />
          <span>Assistant ready</span>
          <span className="connection-label">Gemini</span>
        </div>
        <div className="profile-card">
          <div className="avatar">U</div>
          <div className="profile-copy"><strong>{authUser?.email ?? "Your workspace"}</strong><small>{authUser?.role ?? "Personal assistant"}</small></div>
        </div>
      </aside>

      <section className="main-panel" id="home">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><span className="crumb-slash">/</span><strong>{viewTitles[activeView] ?? "AI Assistant"}</strong></div>
          <div className="topbar-right">
            <span className="secure-label"><span aria-hidden="true">⌑</span> Private workspace</span>
            <span className="topbar-divider" />
            <button className="subtle-button theme-button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>{theme === "dark" ? "Light" : "Dark"}</button>
            {authRequired && <button className="subtle-button" onClick={signOut}>Sign out</button>}
          </div>
        </header>

        <div className={`conversation-area ${activeView === "assistant" && messages.length ? "has-messages" : ""}`}>
          {activeView === "overview" ? (
            <OverviewView onNavigate={setActiveView} />
          ) : activeView === "incidents" ? (
            <IncidentView />
          ) : activeView === "agent" ? (
            <AgentView />
          ) : activeView === "mcp" ? (
            <MCPView />
          ) : activeView === "approvals" ? (
            <ApprovalsView />
          ) : activeView === "analytics" ? (
            <AnalyticsView />
          ) : activeView === "settings" ? (
            <SettingsView />
          ) : activeView === "knowledge" ? (
            <KnowledgeBasePanel
              documents={documents}
              selectedFile={selectedFile}
              setSelectedFile={setSelectedFile}
              isUploading={isUploading}
              onUpload={uploadDocument}
              query={knowledgeQuery}
              setQuery={setKnowledgeQuery}
              isSearching={isSearching}
              onSearch={searchKnowledge}
              searchResults={searchResults}
              message={knowledgeMessage}
              onDelete={removeDocument}
            />
          ) : messages.length === 0 ? (
            <div className="welcome-content">
              <div className="welcome-mark"><SparkleMark /></div>
              <div className="eyebrow"><span /> YOUR AI WORKSPACE</div>
              <h1>Good ideas start<br />with a <span>conversation.</span></h1>
              <p className="welcome-description">Ask a question, explore an idea, or get help moving work forward. What can I help you with today?</p>

              <div className="suggestion-grid">
                {suggestions.map((item) => (
                  <button className="suggestion-card" key={item.title} onClick={() => sendMessage(item.prompt)}>
                    <span className="suggestion-icon">{item.icon}</span>
                    <span className="suggestion-title">{item.title}</span>
                    <span className="suggestion-prompt">{item.prompt}</span>
                    <span className="suggestion-arrow" aria-hidden="true">↗</span>
                  </button>
                ))}
              </div>
              <div className="privacy-note"><span aria-hidden="true">◇</span> Your conversations stay in this workspace.</div>
            </div>
          ) : (
            <div className="message-list" aria-live="polite">
              {messages.map((message) => (
                <article className={`message-row ${message.role}`} key={message.id}>
                  {message.role === "assistant" && <div className="message-avatar"><SparkleMark /></div>}
                  <div className="message-content">
                    <div className="message-author">{message.role === "assistant" ? "KAIRA" : "You"}</div>
                    <div className={`message-bubble ${message.role === "assistant" ? "markdown-content" : ""}`}>
                      {message.role === "assistant" ? (
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.text}</ReactMarkdown>
                      ) : message.text}
                    </div>
                    {message.role === "assistant" && message.sources?.length > 0 && (
                      <div className="message-sources">
                        <div className="source-heading">Sources</div>
                        {message.sources.map((source, index) => (
                          <details className="source-card" key={`${source.document_id}-${source.chunk_index}`}>
                            <summary><span>[S{index + 1}]</span> {source.filename}</summary>
                            <p>{source.excerpt}</p>
                          </details>
                        ))}
                      </div>
                    )}
                  </div>
                  {message.role === "user" && <div className="user-avatar">U</div>}
                </article>
              ))}
              {isLoading && (
                <article className="message-row assistant">
                  <div className="message-avatar"><SparkleMark /></div>
                  <div className="message-content">
                    <div className="message-author">KAIRA</div>
                    <div className="message-bubble typing-bubble" aria-label="Assistant is thinking">
                      <span /><span /><span />
                    </div>
                  </div>
                </article>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        {activeView === "assistant" && <div className="composer-wrap">
          {error && <div className="error-banner" role="alert">{error}</div>}
          <form className="composer" onSubmit={handleSubmit}>
            <textarea
              ref={textareaRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything, or describe what you need..."
              aria-label="Message the AI assistant"
              rows={1}
              maxLength={4000}
              disabled={isLoading}
            />
            <div className="composer-toolbar">
              <div className="composer-hint"><kbd>↵</kbd> to send <span>·</span> <kbd>⇧ ↵</kbd> for a new line</div>
              <div className="composer-actions">
                <span className="character-count">{draft.length > 0 ? `${draft.length}/4000` : ""}</span>
                <button className="send-button" type="submit" disabled={!draft.trim() || isLoading} aria-label="Send message">
                  {isLoading ? <span className="send-spinner" /> : <span aria-hidden="true">↑</span>}
                </button>
              </div>
            </div>
          </form>
          <p className="disclaimer">AI can make mistakes. Review important information before using it.</p>
        </div>}
      </section>
    </main>
  );
}

function KnowledgeBasePanel({
  documents,
  selectedFile,
  setSelectedFile,
  isUploading,
  onUpload,
  query,
  setQuery,
  isSearching,
  onSearch,
  searchResults,
  message,
  onDelete,
}) {
  return (
    <div className="knowledge-page">
      <div className="knowledge-intro">
        <div className="knowledge-eyebrow">COMPANY KNOWLEDGE</div>
        <h1>Ground answers in<br /><span>your documentation.</span></h1>
        <p>Add runbooks, API guides, and policies. The assistant retrieves relevant passages and shows where its answers came from.</p>
      </div>

      <div className="knowledge-columns">
        <section className="knowledge-card">
          <div className="knowledge-card-heading">
            <div><h2>Add a document</h2><p>PDF, TXT, or Markdown · up to 10 MB</p></div>
            <span className="knowledge-card-icon">＋</span>
          </div>
          <form className="upload-form" onSubmit={onUpload}>
            <label className="file-picker">
              <input
                type="file"
                accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
                onChange={(event) => setSelectedFile(event.target.files?.[0] || null)}
              />
              <span className="file-picker-icon">↥</span>
              <span><strong>{selectedFile ? selectedFile.name : "Choose a file to upload"}</strong><small>Text is extracted and indexed locally</small></span>
            </label>
            <button className="primary-button" type="submit" disabled={!selectedFile || isUploading}>
              {isUploading ? "Indexing document…" : "Add to knowledge base"}
            </button>
          </form>
          {message && <div className="knowledge-notice" role="status">{message}</div>}
        </section>

        <section className="knowledge-card search-card">
          <div className="knowledge-card-heading">
            <div><h2>Try semantic search</h2><p>Find passages by meaning, not just exact words.</p></div>
            <span className="knowledge-card-icon">⌕</span>
          </div>
          <form className="knowledge-search-form" onSubmit={onSearch}>
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Ask about your documents…" maxLength={2000} />
            <button className="primary-button" type="submit" disabled={!query.trim() || isSearching}>{isSearching ? "Searching…" : "Search"}</button>
          </form>
          {searchResults.length > 0 ? (
            <div className="knowledge-results">
              {searchResults.map((result) => (
                <article className="knowledge-result" key={`${result.document_id}-${result.chunk_index}`}>
                  <strong>{result.filename} · passage {result.chunk_index + 1}</strong>
                  <p>{result.excerpt}</p>
                </article>
              ))}
            </div>
          ) : query && !isSearching && !message ? (
            <div className="search-empty">No matching passages found. Try another wording or add more documentation.</div>
          ) : null}
        </section>
      </div>

      <section className="knowledge-card document-library">
        <div className="knowledge-card-heading">
          <div><h2>Indexed documents</h2><p>{documents.length} {documents.length === 1 ? "document" : "documents"} in this workspace</p></div>
          <span className="document-count">{documents.length.toString().padStart(2, "0")}</span>
        </div>
        {documents.length === 0 ? (
          <div className="documents-empty"><span>▤</span><strong>Your knowledge base is empty</strong><small>Upload a document to make it searchable by the assistant.</small></div>
        ) : (
          <div className="document-list">
            {documents.map((document) => (
              <article className="document-row" key={document.id}>
                <span className="document-file-icon">{document.media_type === "application/pdf" ? "PDF" : "TXT"}</span>
                <div className="document-main"><strong>{document.filename}</strong><small>{document.chunk_count} passages · {new Date(document.uploaded_at).toLocaleDateString()}</small></div>
                <span className={`document-status ${document.status}`}>{document.status}</span>
                {document.status !== "processing" && <button className="remove-document" onClick={() => onDelete(document.id)} aria-label={`Remove ${document.filename}`}>×</button>}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default App;
