import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Bell } from "lucide-react";
import Badge from "../common/Badge";
import WhatsNewLines from "./WhatsNewLines";
import { when } from "../../utils/updates";
import { C, FONT_DISPLAY, R } from "../../styles/theme";

const WIDTH = 384;  // px, the panel's width (narrower on small screens)

// The top bar's bell: a dot when an update finished since the user last looked; opens the latest update's "what's new"
// in a panel under it (on document.body, so the top bar can't clip it). Esc, a click outside or the bell again closes it.
export default function UpdatesBell({ latest, unseen, onOpen }) {
  const [at, setAt] = useState(null);  // {top, right} of the open panel in the window, or null when closed
  const button = useRef(null);
  const panel = useRef(null);
  const toggle = () => {
    if (at) { setAt(null); return; }
    const r = button.current.getBoundingClientRect();
    setAt({ top: r.bottom + 8, right: Math.max(12, window.innerWidth - r.right) });
    onOpen();
  };
  useEffect(() => {
    if (!at) return;
    const close = e => {
      if (!panel.current?.contains(e.target) && !button.current?.contains(e.target)) setAt(null);
    };
    const esc = e => { if (e.key === "Escape") { setAt(null); button.current?.focus(); } };
    const away = () => setAt(null);
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", esc);
    window.addEventListener("resize", away);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", esc);
      window.removeEventListener("resize", away);
    };
  }, [at]);
  let bellLabel = "What's new";
  if (unseen) bellLabel = "What's new (new update)";
  // the latest update's outcome: failures first, then how many sources changed
  let badgeVariant = "secondary", badgeText = "No changes";
  if (latest?.failed) {
    badgeVariant = "destructive";
    badgeText = `${latest.failed} failed`;
  } else if (latest?.changed) {
    badgeVariant = "success";
    badgeText = `${latest.changed} updated`;
  }
  return (
    <>
      <button ref={button} type="button" className="bell-button" onClick={toggle} aria-expanded={!!at} aria-haspopup="dialog"
        aria-label={bellLabel} style={s.bell}>
        <Bell size={18} aria-hidden="true" />
        {unseen && <span style={s.dot} />}
      </button>
      {at && createPortal(
        <div ref={panel} role="dialog" aria-label="What's new" style={{ ...s.panel, top: at.top, right: at.right }}>
          <div style={s.head}>
            <span style={s.title}>What's new</span>
            {latest && (
              <Badge variant={badgeVariant}>
                {badgeText}
              </Badge>
            )}
          </div>
          {latest && (
            <>
              <div style={s.when}>Update finished {when(latest.finished_at)}</div>
              <WhatsNewLines lines={latest.lines} limit={6} />
              <a href="#/sources" className="bell-link" style={s.link} onClick={() => setAt(null)}>Update history</a>
            </>
          )}
          {!latest && <div style={s.empty}>No update yet.</div>}
        </div>,
        document.body
      )}
    </>
  );
}

const s = {
  bell: { position: "relative", display: "flex", alignItems: "center", justifyContent: "center", width: 36, height: 36,
          border: 0, borderRadius: R.control, background: "transparent", color: C.muted, cursor: "pointer" },
  dot: { position: "absolute", right: 6, top: 6, width: 8, height: 8, borderRadius: "50%", background: C.caution,
         boxShadow: `0 0 0 2px ${C.bg}` },
  panel: { position: "fixed", zIndex: 60, width: WIDTH, maxWidth: "calc(100vw - 24px)", boxSizing: "border-box",
           padding: 16, background: C.raised, color: C.text, border: `1px solid ${C.line}`, borderRadius: R.panel,
           boxShadow: C.shadowFloat },
  head: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 12 },
  title: { fontFamily: FONT_DISPLAY, fontSize: 16, fontWeight: 700 },
  when: { fontSize: 12, color: C.muted, marginBottom: 12 },
  link: { display: "inline-block", marginTop: 16, fontSize: 14, fontWeight: 600, color: C.link, textDecoration: "none" },
  empty: { fontSize: 14, color: C.muted }
};
