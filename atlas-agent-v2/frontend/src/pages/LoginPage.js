import React, { useEffect, useState } from "react";
import { getAccounts } from "../api/client";
import { C, R, ui } from "../styles/theme";
import Logo from "../components/common/Logo";
import ThemeToggle from "../components/common/ThemeToggle";
import AppBackdrop from "../components/common/AppBackdrop";
import Icon from "../components/common/Icon";
import { ChevronLeft } from "lucide-react";

// MOCK sign-in (backend/app/routes/auth.py): the first thing Atlas shows. The form signs in a test account by its email
// (no password check); the developer list below signs one in with a click. Real sign-in replaces both.
//   onBack: back to the front page (pages/LandingPage.js)
export default function LoginPage({ onSignIn, onBack = null }) {
  const [accounts, setAccounts] = useState(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState(null);

  useEffect(() => {
    getAccounts().then(setAccounts).catch(e => setError(e.message));
  }, []);

  const submit = e => {
    e.preventDefault();
    const hit = (accounts || []).find(a => a.email && a.email.toLowerCase() === email.trim().toLowerCase());
    if (hit) onSignIn(hit); else setError("No account for that email.");
  };

  return (
    <div style={s.page}>
      <AppBackdrop layout="login" />
      {onBack && <button type="button" style={s.back} onClick={onBack}><Icon as={ChevronLeft} />Atlas</button>}
      <div style={s.toggle}><ThemeToggle /></div>
      <div style={s.card}>
        <div style={s.brand}><Logo size={30} fontSize={32} byline /></div>
        <form onSubmit={submit} style={s.form}>
          <label style={s.field} htmlFor="login-email"><span style={ui.label}>Email</span>
            <input id="login-email" type="email" autoComplete="username" value={email} style={s.input}
              onChange={e => { setEmail(e.target.value); setError(null); }} />
          </label>
          <label style={s.field} htmlFor="login-password"><span style={ui.label}>Password</span>
            <input id="login-password" type="password" autoComplete="current-password" style={s.input} />
          </label>
          {error && <div style={s.error}>{error}</div>}
          <button type="submit" style={{ ...ui.button, width: "100%" }}>Sign in</button>
        </form>

        {accounts?.length > 0 && (
          <div style={s.dev}>
            <span style={ui.label}>Test accounts</span>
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
        )}
      </div>
    </div>
  );
}

const ROLE_WORD = { admin: "Admin", intermediary: "Intermediary", reviewer: "Reviewer", member: "Member" };

const s = {
  page: { minHeight: "100vh", display: "grid", placeItems: "center", background: C.bg, padding: "24px 16px", boxSizing: "border-box",
          position: "relative", overflow: "hidden" },
  toggle: { position: "absolute", top: 16, right: 16, zIndex: 1 },
  back: { ...ui.linkBtn, position: "absolute", top: 20, left: 16, zIndex: 1, fontSize: 14 },
  card: { width: "min(380px, 100%)", background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.panel, padding: "28px 26px",
          display: "flex", flexDirection: "column", gap: 22, boxShadow: C.shadowFloat, position: "relative" },
  brand: { display: "flex" },
  form: { display: "flex", flexDirection: "column", gap: 14 },
  field: { display: "flex", flexDirection: "column", gap: 5 },
  input: { ...ui.input, minWidth: 0, width: "100%", boxSizing: "border-box" },
  error: { fontSize: 13, color: C.bad },
  dev: { display: "flex", flexDirection: "column", gap: 6, paddingTop: 16, borderTop: `1px solid ${C.line}` },
  account: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, width: "100%", padding: "10px 12px",
             background: C.raised, border: "1px solid transparent", borderRadius: R.control, cursor: "pointer",
             fontFamily: "inherit", textAlign: "left" },
  org: { fontSize: 14, fontWeight: 600, color: C.text },
  role: { fontSize: 12, color: C.textSoft, border: `1px solid ${C.line}`, borderRadius: R.chip, padding: "1px 8px" },
  admin: { color: C.onInk, background: C.text, borderColor: C.text }
};
