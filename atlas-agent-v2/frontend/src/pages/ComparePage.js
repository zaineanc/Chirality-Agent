import React, { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { History, Share2 } from "lucide-react";
import { Filter } from "../components/layout/FilterBar";
import PageHeader from "../components/common/PageHeader";
import Icon from "../components/common/Icon";
import { ViewFrame } from "../components/layout/Frame";
import { monthLabel } from "../components/charts/TimeSeriesChart";
import OperatorPicker from "../components/compare/OperatorPicker";
import ComparePanels, { COLOURS, swatch, compareViews } from "../components/compare/ComparePanels";
import Chips from "../components/common/Chips";
import useRemembered from "../hooks/useRemembered";
import { barButton } from "../components/benchmark/BenchmarkControls";
import useCompareHistory, { hashFor, opsFromHash } from "../hooks/useCompareHistory";
import useMediaQuery from "../hooks/useMediaQuery";
import { getCompare, getCompareOperators, getCompareStarters } from "../api/client";
import { demoOn } from "../demo/anonymize";
import { C, R, ui, styleIf } from "../styles/theme";

// Compare (user, 2026-12-21; design docs/superpowers/specs/2026-12-21-compare-snapshot-public-design.md): 2-4 operators
// (company groups, any of them) side by side on public data. Until two are picked the page offers the picker, the
// starters (ready-made pairs from the latest data) and this browser's recent comparisons; then the dashboard
// (components/compare/ComparePanels.js). The operators ride in the address (#/compare?op=A&op=B), so "Link" shares the
// comparison and Back / a pasted link reopen it; "PDF" prints both pages (print styles in global.css) as of today.
// On a desktop the page fits the window: the dashboard comes in two pages (Overview, Details).
const MAX = 4;

export default function ComparePage({ status, dataVersion, onOperator }) {
  const [operators, setOperators] = useState([]);
  const [starters, setStarters] = useState([]);
  const [picked, setPicked] = useState(opsFromHash);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { history: saved, remember } = useCompareHistory();
  // the guided demo shows made-up names: this browser's real comparisons stay out of sight and out of reach
  const demo = demoOn();
  let history = saved;
  if (demo) history = [];
  const phone = useMediaQuery("(max-width: 860px)");
  const [savedView, setView] = useRemembered("atlas.compare.view", "overview");
  const [printing, setPrinting] = useState(false);

  // "PDF": both pages laid out, then the print dialog once they have drawn, then back to the page shown
  useEffect(() => {
    if (!printing) return undefined;
    const timer = setTimeout(() => {
      window.print();
      setPrinting(false);
    }, 150);
    return () => clearTimeout(timer);
  }, [printing]);

  // a pasted link or Back while on the page
  useEffect(() => {
    const onHash = () => setPicked(opsFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    if (!status) return undefined;
    let live = true;
    getCompareOperators().then(d => { if (live) setOperators(d); }).catch(() => {});
    getCompareStarters().then(d => { if (live) setStarters(d); }).catch(() => {});
    return () => { live = false; };
  }, [status, dataVersion]);

  const choose = next => {
    window.history.replaceState(null, "", hashFor(next));
    setPicked(next);
  };

  useEffect(() => {
    if (!status || picked.length < 2) {
      setData(null);
      return undefined;
    }
    let live = true;
    setLoading(true);
    setError("");
    getCompare(picked)
      .then(d => {
        if (!live) return;
        setData(d);
        if (!demoOn()) remember(picked);
      })
      .catch(e => {
        if (!live) return;
        const message = e.message || String(e);
        // a link naming an operator that no longer exists (after an update): drop exactly those, keep the rest
        const unknown = e.detail?.unknown || [];
        const gone = picked.filter(name => unknown.includes(name));
        if (gone.length) {
          toast.error(message);
          choose(picked.filter(name => !gone.includes(name)));
        } else {
          setError(message);
        }
      })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [status, dataVersion, picked.join("\u0000")]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const colours = COLOURS.slice(0, picked.length);
  let body;
  if (picked.length < 2) {
    body = <Start starters={starters} history={history} onPick={choose} />;
  } else if (error) {
    body = <div style={ui.alert}>{error}</div>;
  } else if (!data) {
    body = <div style={ui.muted}>Loading…</div>;
  } else {
    let opacity = 1;
    if (loading) opacity = 0.5;
    const views = compareViews(data);
    let view = views[0]?.[0];
    if (views.some(([key]) => key === savedView)) view = savedView;
    if (printing) view = "all";
    let tabs = null;
    if (views.length > 1) {
      tabs = <div className="no-print"><Chips compact label="Page" options={views} value={view} onChange={setView} /></div>;
    }
    body = (
      <>
        {tabs}
        <div style={{ ...s.board, opacity }}>
          <ComparePanels data={data} wide={!phone} view={view} onOperator={onOperator} />
        </div>
      </>
    );
  }

  let sub = "";
  if (data) sub = `${monthLabel(data.production.months[data.production.months.length - 1])} · ${data.operators.length} operators`;
  return (
    <ViewFrame full style={styleIf(s.page, !phone, s.pageFit)}>
      <PageHeader band title="Compare" sub={sub} actions={(
        <span className="no-print" style={s.tools}>
          {history.length > 0 && <HistoryMenu history={history} onPick={choose} />}
          {data && picked.length >= 2 && <ShareMenu onPrint={() => setPrinting(true)} />}
        </span>
      )}>
        <Filter label="Operators" className="no-print">
          <div style={s.pick}>
            <OperatorPicker operators={operators} picked={picked} max={MAX} colours={colours} onChange={choose} />
            {picked.length >= 2 && starters.length > 0 && <StarterChips starters={starters} onPick={choose} />}
          </div>
        </Filter>
      </PageHeader>
      {body}
      {/* on paper only: the date and each operator with its colour (the tables' columns are keyed by colour) */}
      <div className="compare-print-head" aria-hidden="true">
        Atlas · Compare · {new Date().toLocaleDateString()}
        {picked.map((name, i) => (
          <span key={name} style={s.printName}><span {...swatch(s.printSwatch, COLOURS[i])} />{name}</span>
        ))}
      </div>
    </ViewFrame>
  );
}

// Fewer than two operators: the starters and the recent comparisons
function Start({ starters, history, onPick }) {
  return (
    <div style={s.start}>
      {starters.length > 0 && (
        <section style={s.startPanel} aria-label="Starters">
          <h3 style={s.title}>Starters</h3>
          {starters.map(st => (
            <button key={st.key} type="button" style={s.startRow} className="bench-row" onClick={() => onPick(st.ops)}>
              <span style={s.startLabel}>{st.label}</span>
              <span style={s.startOps}>{st.ops.join(" vs ")}</span>
            </button>
          ))}
        </section>
      )}
      {history.length > 0 && (
        <section style={s.startPanel} aria-label="Recent">
          <h3 style={s.title}>Recent</h3>
          {history.slice(0, 8).map(h => (
            <button key={h.at} type="button" style={s.startRow} className="bench-row" onClick={() => onPick(h.ops)}>
              <span style={s.startOps}>{h.ops.join(" vs ")}</span>
              <span style={s.when}>{new Date(h.at).toLocaleDateString()}</span>
            </button>
          ))}
        </section>
      )}
    </div>
  );
}

function StarterChips({ starters, onPick }) {
  return (
    <div style={s.chips} role="group" aria-label="Starters">
      {starters.map(st => (
        <button key={st.key} type="button" style={s.chip} title={st.ops.join(" vs ")} onClick={() => onPick(st.ops)}>{st.label}</button>
      ))}
    </div>
  );
}

// A button opening a small menu (closes on a click outside or Esc)
function useMenu() {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", key); };
  }, [open]);
  return { open, setOpen, box };
}

function HistoryMenu({ history, onPick }) {
  const { open, setOpen, box } = useMenu();
  return (
    <span ref={box} style={s.menuWrap}>
      <button type="button" style={barButton} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(o => !o)}>
        <Icon as={History} />History
      </button>
      {open && (
        <span role="menu" style={s.menu}>
          {history.map(h => (
            <button key={h.at} type="button" role="menuitem" style={s.menuItem} className="bench-row"
              onClick={() => { setOpen(false); onPick(h.ops); }}>
              <span style={s.startOps}>{h.ops.join(" vs ")}</span>
              <span style={s.when}>{new Date(h.at).toLocaleDateString()}</span>
            </button>
          ))}
        </span>
      )}
    </span>
  );
}

function ShareMenu({ onPrint }) {
  const { open, setOpen, box } = useMenu();
  const copy = () => {
    setOpen(false);
    navigator.clipboard.writeText(window.location.href)
      .then(() => toast.success("Link copied"))
      .catch(() => toast.error("Couldn't copy the link"));
  };
  const print = () => {
    setOpen(false);
    onPrint();
  };
  return (
    <span ref={box} style={s.menuWrap}>
      <button type="button" style={barButton} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(o => !o)}>
        <Icon as={Share2} />Share
      </button>
      {open && (
        <span role="menu" style={s.menuRight}>
          <button type="button" role="menuitem" style={s.menuItem} className="bench-row" onClick={copy}>Link</button>
          <button type="button" role="menuitem" style={s.menuItem} className="bench-row" onClick={print}>PDF</button>
        </span>
      )}
    </span>
  );
}

const menu = { position: "absolute", top: "calc(100% + 4px)", zIndex: 30, display: "flex", flexDirection: "column",
               minWidth: 160, padding: 4, background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.panel,
               boxShadow: C.shadowFloat };
const s = {
  page: { display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  // a desktop: the window's height, the dashboard taking what the header and picker leave
  pageFit: { flex: 1, minHeight: 0, width: "100%" },
  board: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", transition: "opacity 120ms" },
  tools: { display: "inline-flex", gap: 6 },
  printName: { display: "inline-flex", alignItems: "center", gap: 4, marginLeft: 14 },
  printSwatch: { width: 10, height: 10, borderRadius: 2, display: "inline-block" },
  pick: { display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 8 },
  chips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  start: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 12 },
  startPanel: { display: "flex", flexDirection: "column", gap: 4, padding: "12px 14px", background: C.surface,
                border: `1px solid ${C.line}`, borderRadius: R.panel },
  title: { margin: "0 0 4px", fontSize: 14, fontWeight: 600, color: C.text },
  startRow: { display: "flex", alignItems: "baseline", gap: 10, padding: "6px 8px", border: "none", background: "none",
              font: "inherit", fontSize: 13, color: C.text, textAlign: "left", cursor: "pointer", borderRadius: R.control },
  startLabel: { flex: "none", fontWeight: 600, minWidth: 130 },
  startOps: { flex: 1, minWidth: 0, color: C.textSoft, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  when: { flex: "none", fontSize: 12, color: C.muted },
  menuWrap: { position: "relative" },
  menu: { ...menu, right: 0, width: 420, maxWidth: "calc(100vw - 32px)" },
  menuRight: { ...menu, right: 0 },
  menuItem: { display: "flex", alignItems: "baseline", gap: 10, padding: "6px 8px", border: "none", background: "none",
              font: "inherit", fontSize: 13, color: C.text, textAlign: "left", cursor: "pointer", borderRadius: R.control }
};
