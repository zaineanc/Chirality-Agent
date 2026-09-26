import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import "./App.css";

const PLACEHOLDER_CONVERSATIONS = [
  { id: 1, title: "Operator facility footprint", active: false },
  { id: 2, title: "Water disposal facilities", active: false },
  { id: 3, title: "Montney pools", active: false },
];

// Same keys as OPERATOR_FIELDS in backend/rag/prompt.py
const OPERATOR_FIELDS = [
  "operator", "ba_code", "status", "production", "well_count", "producing_areas_formations",
  "oil_gas_weighting", "operated_infrastructure", "produced_water_indicators", "acquisition_activity",
  "technology_initiatives", "emissions_initiatives", "integrity_events", "operational_priorities", "sources"
];
const NOT_IN_SOURCES = "Not in sources";

const toHeader = key => key.split("_").map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");

const markdownComponents = {
  a: ({ node, children, ...props }) => <a {...props} target="_blank" rel="noreferrer">{children}</a>
};

function App() {
  const [messages, setMessages] = useState([]);
  const [inputValue, setInputValue] = useState("");
  const [loading, setLoading] = useState(false);
  const [previousMessages, setPreviousMessages] = useState(null);
  const [expandedSources, setExpandedSources] = useState({});
  const [conversations, setConversations] = useState(PLACEHOLDER_CONVERSATIONS);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const handleSubmit = async () => {
    const query = inputValue.trim();
    if (!query || loading) return;

    setMessages(prev => [...prev, { role: "user", content: query }]);
    setInputValue("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    setLoading(true);

    try {
      const res = await fetch("http://localhost:8000/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, previous_messages: previousMessages })
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `Backend returned ${res.status}`);
      setPreviousMessages(data.previous_messages);

      setMessages(prev => [...prev, {
        role: "assistant",
        content: data.report || "",
        table: data.table?.operators || [],
        sources: data.sources || {}
      }]);
    } catch (err) {
      console.error(err);
      setMessages(prev => [...prev, {
        role: "assistant",
        content: `Error: ${err.message}. Please try again.`,
        table: [],
        sources: {}
      }]);
    }

    setLoading(false);
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleInputChange = (e) => {
    setInputValue(e.target.value);
    e.target.style.height = "auto";
    e.target.style.height = Math.min(e.target.scrollHeight, 140) + "px";
  };

  const toggleSources = (idx) => {
    setExpandedSources(prev => ({ ...prev, [idx]: !prev[idx] }));
  };

  const handleNewChat = () => {
    setMessages([]);
    setPreviousMessages(null);
    setExpandedSources({});
    setInputValue("");
    const newId = Date.now();
    setConversations(prev => [
      { id: newId, title: "New conversation", active: true },
      ...prev.map(c => ({ ...c, active: false }))
    ]);
  };

  const renderTable = (tableData) => {
    if (!tableData || tableData.length === 0) return null;
    // Hide columns with no evidence for any operator
    const keys = OPERATOR_FIELDS.filter(k =>
      tableData.some(row => row[k] && String(row[k]).trim() !== NOT_IN_SOURCES)
    );
    return (
      <div style={s.tableWrapper}>
        <table style={s.table}>
          <thead>
            <tr>
              {keys.map(k => <th key={k} style={s.th}>{toHeader(k)}</th>)}
            </tr>
          </thead>
          <tbody>
            {tableData.map((row, i) => (
              <tr key={i} style={{ background: i % 2 === 0 ? "#1e2235" : "#1a1d27" }}>
                {keys.map(k => <td key={k} style={s.td}>{row[k]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  const renderMessage = (msg, idx) => {
    if (msg.role === "user") {
      return (
        <div key={idx} className="message-enter" style={s.userRow}>
          <div style={s.userBubble}>
            <div className="user-markdown">
              <ReactMarkdown>{msg.content}</ReactMarkdown>
            </div>
          </div>
          <div style={s.userAvatar}>You</div>
        </div>
      );
    }

    const hasSources = msg.sources && Object.keys(msg.sources).length > 0;
    const hasTable = msg.table && msg.table.length > 0;
    const sourcesOpen = expandedSources[idx];

    return (
      <div key={idx} className="message-enter" style={s.aiRow}>
        <div style={s.aiAvatar}>AI</div>
        <div style={s.aiBubble}>
          <div className="markdown-content">
            <ReactMarkdown components={markdownComponents}>{msg.content}</ReactMarkdown>
          </div>
          {hasTable && renderTable(msg.table)}
          {hasSources && (
            <div style={s.sourcesBox}>
              <button style={s.sourcesBtn} onClick={() => toggleSources(idx)}>
                {sourcesOpen ? "▾" : "▸"} {Object.keys(msg.sources).length} source{Object.keys(msg.sources).length !== 1 ? "s" : ""}
              </button>
              {sourcesOpen && (
                <ul style={s.sourcesList}>
                  {Object.entries(msg.sources).map(([sid, info]) => (
                    <li key={sid} style={s.sourceItem}>
                      <span style={s.sourceBadge}>{sid}</span>
                      <a href={info.url} target="_blank" rel="noreferrer" style={s.sourceLink}>
                        {info.source}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <div style={s.shell}>

      {/* Sidebar */}
      <aside style={s.sidebar}>
        <div style={s.sidebarHeader}>
          <span style={s.sidebarLogo}>⬡ Metafor AI</span>
          <button style={s.newChatBtn} onClick={handleNewChat} title="New chat">＋</button>
        </div>

        <div style={s.convSection}>
          <span style={s.convLabel}>Recent</span>
          {conversations.map(c => (
            <button key={c.id} style={{ ...s.convItem, ...(c.active ? s.convItemActive : {}) }}>
              <span style={s.convIcon}>💬</span>
              <span style={s.convTitle}>{c.title}</span>
            </button>
          ))}
        </div>

        <div style={s.sidebarFooter}>
          <div style={s.footerUser}>
            <div style={s.footerAvatar}>G</div>
            <span style={s.footerName}>Metafor AI</span>
          </div>
        </div>
      </aside>

      {/* Main chat area */}
      <main style={s.main}>

        {/* Top bar */}
        <div style={s.topBar}>
          <span style={s.topBarTitle}>New conversation</span>
          <span style={s.topBarBadge}>RAG · Petrinex</span>
        </div>

        {/* Messages */}
        <div style={s.messagesArea}>
          {messages.length === 0 && (
            <div style={s.emptyState}>
              <div style={s.emptyIcon}>⬡</div>
              <h2 style={s.emptyTitle}>What would you like to know?</h2>
              <p style={s.emptySubtitle}>Ask about Alberta operators, their facilities, fields and formations.</p>
              <div style={s.suggestionRow}>
                {["Profile Canadian Natural Resources' facilities", "Which operators run water disposal facilities?", "Which fields have Montney pools?"].map(q => (
                  <button key={q} style={s.suggestion} onClick={() => { setInputValue(q); textareaRef.current?.focus(); }}>
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => renderMessage(msg, i))}

          {loading && (
            <div className="message-enter" style={s.aiRow}>
              <div style={s.aiAvatar}>AI</div>
              <div style={{ ...s.aiBubble, padding: "14px 16px" }}>
                <span className="typing-dot" style={{ animationDelay: "0ms" }} />
                <span className="typing-dot" style={{ animationDelay: "150ms" }} />
                <span className="typing-dot" style={{ animationDelay: "300ms" }} />
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input bar */}
        <div style={s.inputBar}>
          <div style={s.inputBox}>
            <textarea
              ref={textareaRef}
              style={s.textarea}
              placeholder="Message…"
              value={inputValue}
              rows={1}
              onChange={handleInputChange}
              onKeyDown={handleKeyDown}
            />
            <button
              style={{
                ...s.sendBtn,
                opacity: (loading || !inputValue.trim()) ? 0.35 : 1,
                cursor: (loading || !inputValue.trim()) ? "not-allowed" : "pointer"
              }}
              onClick={handleSubmit}
              disabled={loading || !inputValue.trim()}
            >
              ↑
            </button>
          </div>
          <p style={s.hint}>Enter to send · Shift+Enter for new line</p>
        </div>

      </main>
    </div>
  );
}

const s = {
  shell: {
    display: "flex",
    height: "100vh",
    background: "#1a1d27",
    fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
    color: "#c4ccdf"
  },

  /* ── Sidebar ── */
  sidebar: {
    width: 260,
    minWidth: 260,
    background: "#141720",
    borderRight: "1px solid #252b3b",
    display: "flex",
    flexDirection: "column",
    overflow: "hidden"
  },
  sidebarHeader: {
    padding: "18px 16px 12px",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    borderBottom: "1px solid #252b3b"
  },
  sidebarLogo: {
    fontWeight: 700,
    fontSize: 16,
    color: "#e2e8f4",
    letterSpacing: "-0.3px"
  },
  newChatBtn: {
    background: "#1e2235",
    border: "1px solid #2e3550",
    borderRadius: 8,
    color: "#5a6480",
    cursor: "pointer",
    fontSize: 18,
    width: 32,
    height: 32,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    lineHeight: 1
  },
  convSection: {
    flex: 1,
    overflowY: "auto",
    padding: "12px 8px"
  },
  convLabel: {
    display: "block",
    fontSize: 11,
    fontWeight: 600,
    color: "#363e58",
    textTransform: "uppercase",
    letterSpacing: "0.06em",
    padding: "0 8px 8px"
  },
  convItem: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    width: "100%",
    padding: "8px 10px",
    borderRadius: 8,
    border: "none",
    background: "transparent",
    color: "#5a6480",
    fontSize: 13,
    cursor: "pointer",
    textAlign: "left"
  },
  convItemActive: {
    background: "#1e2235",
    color: "#c4ccdf"
  },
  convIcon: { fontSize: 13, flexShrink: 0 },
  convTitle: {
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap"
  },
  sidebarFooter: {
    borderTop: "1px solid #252b3b",
    padding: "12px 16px"
  },
  footerUser: { display: "flex", alignItems: "center", gap: 10 },
  footerAvatar: {
    width: 30, height: 30, borderRadius: "50%",
    background: "#1e2235",
    border: "1px solid #2e3550",
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: 13, fontWeight: 700, color: "#6b7a9e", flexShrink: 0
  },
  footerName: { fontSize: 13, color: "#4a5270" },

  /* ── Main ── */
  main: {
    flex: 1,
    display: "flex",
    flexDirection: "column",
    overflow: "hidden"
  },
  topBar: {
    padding: "14px 24px",
    borderBottom: "1px solid #252b3b",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    background: "#1a1d27"
  },
  topBarTitle: { fontSize: 15, fontWeight: 600, color: "#e2e8f4" },
  topBarBadge: {
    fontSize: 11, color: "#60a5fa",
    background: "#162038",
    border: "1px solid #1e3258",
    borderRadius: 12, padding: "3px 10px", fontWeight: 500
  },

  messagesArea: {
    flex: 1,
    overflowY: "auto",
    padding: "24px 0",
    display: "flex",
    flexDirection: "column",
    gap: 4
  },

  /* ── Empty state ── */
  emptyState: {
    flex: 1,
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    padding: "60px 24px",
    textAlign: "center"
  },
  emptyIcon: { fontSize: 40, marginBottom: 20, opacity: 0.2 },
  emptyTitle: { fontSize: 22, fontWeight: 600, color: "#e2e8f4", margin: "0 0 10px" },
  emptySubtitle: { fontSize: 14, color: "#4a5270", margin: "0 0 28px" },
  suggestionRow: {
    display: "flex", flexWrap: "wrap", gap: 10,
    justifyContent: "center", maxWidth: 700
  },
  suggestion: {
    background: "#1e2235",
    border: "1px solid #2a3048",
    borderRadius: 10,
    color: "#6b7a9e",
    cursor: "pointer",
    fontSize: 13,
    padding: "10px 16px",
    textAlign: "left",
    transition: "border-color 0.15s"
  },

  /* ── Messages ── */
  userRow: {
    display: "flex",
    justifyContent: "flex-end",
    alignItems: "flex-end",
    gap: 10,
    padding: "6px 24px"
  },
  userBubble: {
    background: "#1e2a45",
    border: "1px solid #2a3a5c",
    borderRadius: "18px 18px 4px 18px",
    padding: "12px 16px",
    maxWidth: 540,
    wordBreak: "break-word"
  },
  userAvatar: {
    width: 30, height: 30, borderRadius: "50%",
    background: "#1e2235",
    border: "1px solid #2e3550",
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: 11, fontWeight: 700, color: "#6b7a9e", flexShrink: 0
  },

  aiRow: {
    display: "flex",
    justifyContent: "flex-start",
    alignItems: "flex-start",
    gap: 10,
    padding: "6px 24px"
  },
  aiAvatar: {
    width: 30, height: 30, borderRadius: "50%",
    background: "#1e2235",
    border: "1px solid #2a3048",
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: 11, fontWeight: 700, color: "#5a6480", flexShrink: 0,
    marginTop: 2
  },
  aiBubble: {
    background: "#1e2235",
    border: "1px solid #252b3b",
    borderRadius: "18px 18px 18px 4px",
    padding: "14px 18px",
    maxWidth: 720,
    wordBreak: "break-word"
  },

  /* ── Sources ── */
  sourcesBox: { marginTop: 14, borderTop: "1px solid #252b3b", paddingTop: 10 },
  sourcesBtn: {
    background: "none", border: "none", color: "#60a5fa",
    cursor: "pointer", fontSize: 12, padding: 0, fontWeight: 500
  },
  sourcesList: { listStyle: "none", margin: "8px 0 0", padding: 0 },
  sourceItem: { display: "flex", alignItems: "center", gap: 8, padding: "4px 0" },
  sourceBadge: {
    background: "#141720", border: "1px solid #2a3048",
    borderRadius: 4, color: "#4a5270", fontSize: 11, padding: "1px 5px", flexShrink: 0
  },
  sourceLink: { color: "#60a5fa", fontSize: 12, textDecoration: "none" },

  /* ── Table ── */
  tableWrapper: { overflowX: "auto", marginTop: 14, borderRadius: 8, border: "1px solid #252b3b" },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 12 },
  th: {
    background: "#141720", color: "#5a6480",
    fontWeight: 600, padding: "8px 12px",
    textAlign: "left", whiteSpace: "nowrap",
    borderBottom: "1px solid #252b3b"
  },
  td: { padding: "8px 12px", color: "#9aa5bf", borderBottom: "1px solid #1e2235", verticalAlign: "top" },

  /* ── Input ── */
  inputBar: {
    padding: "12px 24px 16px",
    borderTop: "1px solid #252b3b",
    background: "#1a1d27"
  },
  inputBox: {
    display: "flex",
    alignItems: "flex-end",
    gap: 10,
    background: "#1e2235",
    border: "1px solid #2a3048",
    borderRadius: 14,
    padding: "8px 8px 8px 16px"
  },
  textarea: {
    flex: 1,
    background: "transparent",
    border: "none",
    outline: "none",
    color: "#c4ccdf",
    fontSize: 14,
    lineHeight: 1.5,
    resize: "none",
    fontFamily: "inherit",
    maxHeight: 140,
    overflowY: "auto"
  },
  sendBtn: {
    width: 34, height: 34, borderRadius: 10,
    background: "#252b3b", border: "1px solid #374060",
    color: "#c4ccdf", fontSize: 18, fontWeight: 700,
    display: "flex", alignItems: "center", justifyContent: "center",
    flexShrink: 0, transition: "opacity 0.15s"
  },
  hint: { fontSize: 11, color: "#2a3048", margin: "6px 0 0", textAlign: "center" }
};

export default App;
