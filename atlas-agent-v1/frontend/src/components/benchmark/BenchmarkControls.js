import React, { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import Icon from "../common/Icon";
import { C, R, ui, tint, styleIf } from "../../styles/theme";

// Small controls the Benchmarks page (pages/BenchmarkPage.js) is built from: chip groups, the Map button, legend keys
// and the info tips' text.

// A row of chips, one picked: options [[key, text]]; `scroll` keeps them on one line, scrolling sideways (phone)
export function Chips({ options, value, onChange, label, scroll = false }) {
  let groupStyle = s.chips;
  if (scroll) groupStyle = s.chipsScroll;
  return (
    <div style={groupStyle} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={String(key)} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={styleIf(s.chip, value === key, s.chipOn)}>{text}</button>
      ))}
    </div>
  );
}

// The bar's small buttons (Guide, Map): a chip with an icon
export const barButton = { ...ui.chip, padding: "3px 10px", fontSize: 12.5, marginLeft: 6 };

// Map: the operator's wells on Home's map; for the admin (`peers`) a menu adds the whole peer group
export function MapButton({ peers, name, onPick }) {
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
  const go = which => { setOpen(false); onPick(which); };
  // the admin's button opens the menu; a member's goes straight to its own wells
  let popup, expanded;
  if (peers) {
    popup = "menu";
    expanded = open;
  }
  const onClick = () => {
    if (peers) setOpen(o => !o);
    else go("own");
  };
  return (
    <span ref={box} style={s.mapWrap}>
      <button type="button" style={barButton} aria-haspopup={popup} aria-expanded={expanded}
        title="Show on map" onClick={onClick}><Icon as={MapPin} />Map</button>
      {open && (
        <span role="menu" style={s.mapMenu}>
          <button type="button" role="menuitem" style={s.mapItem} className="bench-row" onClick={() => go("own")}>{name}</button>
          <button type="button" role="menuitem" style={s.mapItem} className="bench-row" onClick={() => go("peers")}>Peer group</button>
        </span>
      )}
    </span>
  );
}

// A legend entry's mark: a dashed line (the peer P50), a band (P25–P75), or a dot (a square for a quartile)
export function LegendKey({ item }) {
  if (item.dash) return <span style={s.dash} />;
  if (item.band) return <span style={s.band} />;
  let radius = "50%";
  if (item.square) radius = 2;
  return <span style={{ ...s.key, background: item.swatch, borderRadius: radius }} />;
}

// An info tip's text: [[title, text]], one under the other
export function Help({ parts }) {
  return (
    <span style={s.help}>
      {parts.map(([head, text]) => <span key={head}><b style={s.helpHead}>{head}</b>{text}</span>)}
    </span>
  );
}

const s = {
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 5 },
  chipsScroll: { display: "flex", alignItems: "center", gap: 5, overflowX: "auto", flex: "1 1 100%", minWidth: 0,
                 scrollbarWidth: "none" },
  chip: { ...ui.chip, padding: "3px 10px", fontSize: 12.5 },
  chipOn: { ...ui.chipOn, fontWeight: 600 },
  mapWrap: { position: "relative", display: "inline-flex" },
  mapMenu: { position: "absolute", top: "calc(100% + 4px)", right: 0, zIndex: 40, minWidth: 180, padding: 4, display: "flex",
             flexDirection: "column", background: C.surface, border: `1px solid ${C.line}`, borderRadius: R.control,
             boxShadow: C.shadowFloat },
  mapItem: { background: "none", border: "none", borderRadius: R.control - 2, padding: "7px 10px", textAlign: "left",
             color: C.textSoft, fontFamily: "inherit", fontSize: 13.5, cursor: "pointer", whiteSpace: "nowrap" },
  key: { width: 10, height: 10, flex: "none" },
  dash: { width: 16, height: 0, borderTop: "2px dashed var(--series-total)", flex: "none" },
  band: { width: 16, height: 10, background: tint(C.text, 12), flex: "none" },
  help: { display: "flex", flexDirection: "column", gap: 8, width: 300, maxWidth: "100%" },
  helpHead: { display: "block", color: C.text, fontWeight: 700, marginBottom: 1 }
};
