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
  "operator", "ba_code", "status", "production", "well_count", "producing_areas_formations", "oil_gas_weighting",
  "operated_infrastructure", "produced_water_indicators", "acquisition_activity", "integrity_events", "sources"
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
              <tr key={i} style={{ background: i % 2 === 0 ? C.panel : C.panelAlt }}>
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
          <div>
            <div style={s.sidebarLogo}>Atlas</div>
            <div style={s.sidebarTagline}>by Chirality</div>
          </div>
          <button style={s.newChatBtn} onClick={handleNewChat} title="New chat">＋</button>
        </div>

        <div style={s.convSection}>
          <span style={s.convLabel}>Recent</span>
          {conversations.map(c => (
            <button key={c.id} style={{ ...s.convItem, ...(c.active ? s.convItemActive : {}) }}>
              <span style={s.convIcon}>›</span>
              <span style={s.convTitle}>{c.title}</span>
            </button>
          ))}
        </div>

        <div style={s.sidebarFooter}>
          <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.footerLogo} />
        </div>
      </aside>

      {/* Main chat area */}
      <main style={s.main}>

        {/* Top bar */}
        <div style={s.topBar}>
          <span style={s.topBarTitle}>New conversation</span>
          <span style={s.topBarBadge}>Petrinex · Alberta</span>
        </div>

        {/* Messages */}
        <div style={s.messagesArea}>
          {messages.length === 0 && (
            <div style={s.emptyState}>
              <div style={s.emptyIcon}>Atlas</div>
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

// Palette from chiralityresearch.org: grey background, gold accents, white text, square corners
const C = {
  bg: "#525252",          // page background (site hero)
  header: "#333333",      // darker grey the site header fades from
  sidebar: "#3A3A3A",
  panel: "#454545",       // message bubbles, table rows
  panelAlt: "#4D4D4D",
  border: "#5C5C5C",
  text: "#FFFFFF",
  textSoft: "#F2F2F2",
  muted: "#B4B5B5",       // site secondary grey
  gold: "#FFD757",        // site primary accent
  black: "#000000"
};
const FONT = "'Roboto Condensed', 'Arial Narrow', sans-serif";

const s = {
  shell: {
    display: "flex",
    height: "100vh",
    background: C.bg,
    fontFamily: FONT,
    color: C.textSoft
  },

  /* ── Sidebar ── */
  sidebar: {
    width: 260,
    minWidth: 260,
    background: C.sidebar,
    borderRight: `1px solid ${C.header}`,
    display: "flex",
    flexDirection: "column",
    overflow: "hidden"
  },
  sidebarHeader: {
    padding: "18px 16px 14px",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    background: `linear-gradient(180deg, ${C.header} 0%, ${C.sidebar} 100%)`,
    borderBottom: `1px solid ${C.border}`
  },
  sidebarLogo: {
    fontWeight: 700,
    fontSize: 26,
    color: C.gold,
    textTransform: "uppercase",
    letterSpacing: "0.08em",
    lineHeight: 1
  },
  sidebarTagline: {
    fontWeight: 300,
    fontSize: 13,
    color: C.text,
    letterSpacing: "0.04em",
    marginTop: 4
  },
  newChatBtn: {
    background: C.gold,
    border: "none",
    borderRadius: 2,
    color: C.black,
    cursor: "pointer",
    fontSize: 18,
    fontWeight: 700,
    width: 32,
    height: 32,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    lineHeight: 1,
    boxShadow: "0 2px 4px rgba(0,0,0,0.25)"
  },
  convSection: {
    flex: 1,
    overflowY: "auto",
    padding: "12px 8px"
  },
  convLabel: {
    display: "block",
    fontSize: 12,
    fontWeight: 700,
    color: C.muted,
    textTransform: "uppercase",
    letterSpacing: "0.08em",
    padding: "0 8px 8px"
  },
  convItem: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    width: "100%",
    padding: "8px 10px",
    borderRadius: 2,
    border: "none",
    borderLeft: "3px solid transparent",
    background: "transparent",
    color: C.muted,
    fontFamily: FONT,
    fontSize: 14,
    cursor: "pointer",
    textAlign: "left"
  },
  convItemActive: {
    background: C.panel,
    color: C.gold,
    borderLeft: `3px solid ${C.gold}`
  },
  convIcon: { fontSize: 14, flexShrink: 0 },
  convTitle: {
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap"
  },
  sidebarFooter: {
    borderTop: `1px solid ${C.border}`,
    padding: "14px 16px"
  },
  footerLogo: { width: "100%", maxWidth: 200, display: "block", opacity: 0.9 },

  /* ── Main ── */
  main: {
    flex: 1,
    display: "flex",
    flexDirection: "column",
    overflow: "hidden"
  },
  topBar: {
    padding: "14px 24px",
    borderBottom: `1px solid ${C.border}`,
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    background: `linear-gradient(180deg, ${C.header} 0%, ${C.bg} 100%)`
  },
  topBarTitle: { fontSize: 16, fontWeight: 400, color: C.text, letterSpacing: "0.02em" },
  topBarBadge: {
    fontSize: 12, color: C.gold,
    background: "transparent",
    border: `1px solid ${C.gold}`,
    borderRadius: 2, padding: "3px 10px", fontWeight: 400,
    textTransform: "uppercase", letterSpacing: "0.06em"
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
  emptyIcon: {
    fontSize: 14, fontWeight: 700, color: C.muted, marginBottom: 14,
    textTransform: "uppercase", letterSpacing: "0.3em"
  },
  emptyTitle: { fontSize: 34, fontWeight: 700, color: C.gold, margin: "0 0 10px" },
  emptySubtitle: { fontSize: 18, fontWeight: 300, color: C.text, margin: "0 0 28px" },
  suggestionRow: {
    display: "flex", flexWrap: "wrap", gap: 10,
    justifyContent: "center", maxWidth: 700
  },
  suggestion: {
    background: C.panel,
    border: `1px solid ${C.border}`,
    borderRadius: 2,
    color: C.text,
    cursor: "pointer",
    fontFamily: FONT,
    fontSize: 14,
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
    background: C.header,
    border: `1px solid ${C.border}`,
    borderRadius: 4,
    padding: "12px 16px",
    maxWidth: 540,
    wordBreak: "break-word"
  },
  userAvatar: {
    width: 30, height: 30, borderRadius: 2,
    background: C.header,
    border: `1px solid ${C.border}`,
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: 11, fontWeight: 700, color: C.text, flexShrink: 0
  },

  aiRow: {
    display: "flex",
    justifyContent: "flex-start",
    alignItems: "flex-start",
    gap: 10,
    padding: "6px 24px"
  },
  aiAvatar: {
    width: 30, height: 30, borderRadius: 2,
    background: C.gold,
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: 11, fontWeight: 700, color: C.black, flexShrink: 0,
    marginTop: 2
  },
  aiBubble: {
    background: C.panel,
    border: `1px solid ${C.border}`,
    borderRadius: 4,
    padding: "14px 18px",
    maxWidth: 960,  // wide enough for the operator table
    wordBreak: "break-word"
  },

  /* ── Sources ── */
  sourcesBox: { marginTop: 14, borderTop: `1px solid ${C.border}`, paddingTop: 10 },
  sourcesBtn: {
    background: "none", border: "none", color: C.gold, fontFamily: FONT,
    cursor: "pointer", fontSize: 13, padding: 0, fontWeight: 700,
    textTransform: "uppercase", letterSpacing: "0.04em"
  },
  sourcesList: { listStyle: "none", margin: "8px 0 0", padding: 0 },
  sourceItem: { display: "flex", alignItems: "center", gap: 8, padding: "4px 0" },
  sourceBadge: {
    background: C.header, border: `1px solid ${C.border}`,
    borderRadius: 2, color: C.muted, fontSize: 11, padding: "1px 5px", flexShrink: 0
  },
  sourceLink: { color: C.gold, fontSize: 13, textDecoration: "none" },

  /* ── Table ── */
  tableWrapper: { overflowX: "auto", marginTop: 14, borderRadius: 2, border: `1px solid ${C.border}` },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: {
    background: C.header, color: C.gold,
    fontWeight: 700, padding: "8px 12px",
    textAlign: "left", whiteSpace: "nowrap",
    textTransform: "uppercase", letterSpacing: "0.04em",
    borderBottom: `1px solid ${C.border}`
  },
  td: { padding: "8px 12px", color: C.textSoft, borderBottom: `1px solid ${C.border}`, verticalAlign: "top" },

  /* ── Input ── */
  inputBar: {
    padding: "12px 24px 16px",
    borderTop: `1px solid ${C.border}`,
    background: C.bg
  },
  inputBox: {
    display: "flex",
    alignItems: "flex-end",
    gap: 10,
    background: C.panel,
    border: `1px solid ${C.border}`,
    borderRadius: 4,
    padding: "8px 8px 8px 16px"
  },
  textarea: {
    flex: 1,
    background: "transparent",
    border: "none",
    outline: "none",
    color: C.text,
    fontSize: 15,
    lineHeight: 1.5,
    resize: "none",
    fontFamily: "inherit",
    maxHeight: 140,
    overflowY: "auto"
  },
  sendBtn: {
    width: 34, height: 34, borderRadius: 2,
    background: C.gold, border: "none",
    color: C.black, fontSize: 18, fontWeight: 700,
    display: "flex", alignItems: "center", justifyContent: "center",
    flexShrink: 0, transition: "opacity 0.15s",
    boxShadow: "0 2px 4px rgba(0,0,0,0.25)"
  },
  hint: { fontSize: 12, color: C.muted, margin: "6px 0 0", textAlign: "center" }
};

export default App;
