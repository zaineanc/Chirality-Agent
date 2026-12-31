import React, { useEffect, useRef, useState } from "react";
import { getAccounts } from "../../api/client";
import { C, FONT_DISPLAY, R, tint, ui } from "../../styles/theme";
import { X } from "lucide-react";
import Icon from "../common/Icon";
import Logo from "../common/Logo";

// The mock sign-in (backend/app/routes/auth.py) as a popup over the front page (user, 2026-12-31: "make the sign page a
// popup on the home page ... in the style of the home page"). The page blurs behind a collage of Atlas on a laptop, a
// tablet and a phone (the front page's own stills, public/landing/, no company named) that drifts in around the card.
// The form signs in a test account by its email (no password check); the list below signs one in with a click. Real
// sign-in replaces both. Esc, the close button or a click outside closes it; motion in global.css (.signin-*), still
// with reduced motion.
//   onSignIn(account), onClose()
const OUT_MS = 220;
// the collage: each still, where it rests and its turn coming in (--i); `extra` ones are left out on a phone
const SHOTS = [
  { file: "desk-snapshot", themed: true, frame: "laptop", style: { left: "-5%", top: "7%", width: "37%" } },
  { file: "desk-incidents", themed: true, frame: "laptop", style: { right: "-7%", top: "-5%", width: "35%" }, extra: true },
  { file: "desk-landsales", themed: true, frame: "laptop", style: { left: "-2%", bottom: "-12%", width: "33%" }, extra: true },
  { file: "tablet-operators", themed: true, frame: "tablet", style: { right: "-3%", bottom: "-10%", width: "24%" } },
  { file: "phone-map-dark", themed: false, frame: "phone", style: { right: "25%", bottom: "-20%", width: "9%" }, extra: true }
];
const ROLE_WORD = { admin: "Admin", intermediary: "Intermediary", reviewer: "Reviewer", member: "Member" };

function reducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
}

function shotSource(shot, theme) {
  let name = shot.file;
  if (shot.themed) name = `${shot.file}-${theme}`;
  return `${process.env.PUBLIC_URL}/landing/${name}.jpg`;
}

export default function SignInDialog({ theme, onSignIn, onClose }) {
  const [accounts, setAccounts] = useState(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState(null);
  const [leaving, setLeaving] = useState(false);
  const emailBox = useRef(null);

  useEffect(() => {
    getAccounts().then(setAccounts).catch(e => setError(e.message));
  }, []);

  // play the way out, then close (at once with reduced motion)
  const close = () => {
    if (reducedMotion()) {
      onClose();
      return;
    }
    setLeaving(true);
    window.setTimeout(onClose, OUT_MS);
  };
  const closeRef = useRef(close);
  closeRef.current = close;

  // the page under it stays put while it is open; Esc closes; the email box takes the typing
  useEffect(() => {
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = e => {
      if (e.key === "Escape") closeRef.current();
    };
    window.addEventListener("keydown", onKey);
    emailBox.current?.focus({ preventScroll: true });
    return () => {
      document.body.style.overflow = before;
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  const submit = e => {
    e.preventDefault();
    const hit = (accounts || []).find(a => a.email && a.email.toLowerCase() === email.trim().toLowerCase());
    if (hit) onSignIn(hit); else setError("No account for that email.");
  };

  let layerClass = "signin-layer";
  if (leaving) layerClass = "signin-layer signin-leaving";
  return (
    <div className={layerClass} style={s.layer}>
      <div style={s.scrim} className="signin-scrim" onClick={close} aria-hidden="true" />
      <div style={s.collage} className="signin-collage" aria-hidden="true">
        <div style={s.glow} className="signin-glow" />
        {SHOTS.map((shot, i) => {
          let className = `signin-shot signin-${shot.frame}`;
          if (shot.extra) className = `${className} signin-extra`;
          return (
            <div key={shot.file} className={className} style={{ ...s.shot, ...s[shot.frame], ...shot.style, "--i": i }}>
              <img src={shotSource(shot, theme)} alt="" draggable={false} style={s.img} />
            </div>
          );
        })}
      </div>

      <div role="dialog" aria-modal="true" aria-labelledby="signin-title" style={s.card} className="signin-card">
        <button type="button" style={s.close} onClick={close} aria-label="Close"><Icon as={X} size={18} /></button>
        <Logo fontSize={26} byline />
        <h2 id="signin-title" style={s.title}>Sign in to Atlas</h2>
        <form onSubmit={submit} style={s.form}>
          <label style={s.field} htmlFor="signin-email"><span style={ui.label}>Email</span>
            <input id="signin-email" ref={emailBox} type="email" autoComplete="username" value={email} style={s.input}
              onChange={e => { setEmail(e.target.value); setError(null); }} />
          </label>
          <label style={s.field} htmlFor="signin-password"><span style={ui.label}>Password</span>
            <input id="signin-password" type="password" autoComplete="current-password" style={s.input} />
          </label>
          {error && <div style={s.error}>{error}</div>}
          <button type="submit" style={{ ...ui.button, ...s.submit }}>Sign in</button>
        </form>

        {accounts?.length > 0 && (
          <div style={s.dev}>
            <span style={ui.label}>Test accounts</span>
            <div style={s.accounts}>
              {accounts.map(a => {
                let roleStyle = s.role;
                const roleLabel = ROLE_WORD[a.role] || "Member";
                if (a.role === "admin") roleStyle = { ...s.role, ...s.admin };
                return (
                  <button key={a.id} type="button" className="bench-row" style={s.account} onClick={() => onSignIn(a)}>
                    <span style={s.org}>{a.organization}</span>
                    <span style={roleStyle}>{roleLabel}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

const s = {
  layer: { position: "fixed", inset: 0, zIndex: 200, display: "grid", placeItems: "center", padding: "24px 16px",
           boxSizing: "border-box", overflowY: "auto" },
  scrim: { position: "fixed", inset: 0, background: tint(C.bg, 72), backdropFilter: "blur(14px)",
           WebkitBackdropFilter: "blur(14px)" },
  collage: { position: "fixed", inset: 0, overflow: "hidden", pointerEvents: "none" },
  glow: { position: "absolute", left: "50%", top: "50%", width: "60vmax", height: "60vmax", borderRadius: "50%",
          background: `radial-gradient(circle, ${tint(C.brand, 22)} 0%, ${tint(C.brand, 0)} 62%)` },
  shot: { position: "absolute", background: C.bezel, boxShadow: C.shadowFloat, overflow: "hidden" },
  laptop: { borderRadius: R.float, padding: 6, border: `1px solid ${C.line}` },
  tablet: { borderRadius: 18, padding: 10 },
  phone: { borderRadius: 22, padding: 6 },
  img: { display: "block", width: "100%", height: "auto", borderRadius: R.control },
  card: { position: "relative", width: "min(400px, 100%)", boxSizing: "border-box", padding: "30px 28px 26px",
          display: "flex", flexDirection: "column", gap: 18, background: tint(C.surface, 88),
          backdropFilter: "blur(18px)", WebkitBackdropFilter: "blur(18px)", border: `1px solid ${C.line}`,
          borderRadius: 16, boxShadow: C.shadowFloat },
  close: { ...ui.linkBtn, position: "absolute", top: 14, right: 14, color: C.muted, padding: 4 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 30, fontWeight: 700, color: C.text, lineHeight: 1.05,
           letterSpacing: "-0.035em" },
  form: { display: "flex", flexDirection: "column", gap: 14 },
  field: { display: "flex", flexDirection: "column", gap: 5 },
  input: { ...ui.input, minWidth: 0, width: "100%", boxSizing: "border-box", padding: "9px 11px" },
  error: { fontSize: 13, color: C.bad },
  submit: { width: "100%", padding: "11px 24px", fontSize: 15 },
  dev: { display: "flex", flexDirection: "column", gap: 8, paddingTop: 16, borderTop: `1px solid ${C.line}` },
  accounts: { display: "flex", flexDirection: "column", gap: 6 },
  account: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, width: "100%",
             padding: "10px 12px", background: C.raised, border: "1px solid transparent", borderRadius: R.control,
             cursor: "pointer", fontFamily: "inherit", textAlign: "left" },
  org: { fontSize: 14, fontWeight: 600, color: C.text },
  role: { fontSize: 12, color: C.textSoft, border: `1px solid ${C.line}`, borderRadius: R.chip, padding: "1px 8px" },
  admin: { color: C.onInk, background: C.text, borderColor: C.text }
};
