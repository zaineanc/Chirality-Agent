import React, { useEffect, useState } from "react";
import InfoTip from "../common/InfoTip";
import { postMapCompare } from "../../api/client";
import { whole } from "../../utils/units";
import { markStyle } from "../../constants/map";
import { FigureTable, PlaceLine, figureRows } from "./compareFigures";
import { ChevronRight, Lasso, Maximize2, MousePointerClick, X } from "lucide-react";
import Icon from "../common/Icon";
import { C, R, ui, styleIf } from "../../styles/theme";

// Home's Compare panel: two operators side by side, kept short; the charts (Aligned by producing month, Calendar by
// month) and every figure are in its More details window. Each side is the operator's wells as the map shows them
// (All) or the wells picked for it (Picked): a well clicked, or inside an area drawn, while a pick tool is on joins
// its own operator's side, and a side turns to Picked with its first pick. Under the sides: the per-well figures in
// brief (wells, 3-mo, 12-mo, latest, B's difference from A) and a single well's place among the other side.
// Every number comes from /map/compare (map_data.compare / compare_wells); the panel only shows them.
//   operators: [{ name, colour, shape }] (two, or [] while fewer are picked); query: the map's filters; picker: the
//   operator picker while fewer than two are picked; picks: the well IDs picked, onPicks(list); tool: "click" |
//   "area" | null, onTool(tool); allSides / onAllSides: a side switched back to All; onMore(page): the More details
//   window (page "Wells:<operator>" opens on that operator's picked wells)
const CHIPS_SHOWN = 4;  // picked wells shown per side before "+n" (which opens the full list in the window)

// each side's scope for /map/compare: "all" when switched back to All, else "auto" (Picked once it has a pick)
export function compareScopes(allSides) {
  return allSides.map(all => {
    if (all) return "all";
    return "auto";
  });
}

export default function ComparePanel({ operators, picked = [], query, dataVersion, picker, onMore, picks = [],
                                       onPicks, tool, onTool, allSides = [false, false], onAllSides }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const body = { ...query, picks, scopes: compareScopes(allSides) };
  const key = JSON.stringify(body);
  const ready = operators.length === 2;

  useEffect(() => {
    if (!ready) return;
    let current = true;
    setError(null);
    postMapCompare(body)
      .then(d => { if (current) setData(d); })
      .catch(e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [key, ready, dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  // a side with no picks left goes back to following its picks (its next pick makes it Picked again)
  useEffect(() => {
    if (!data || !allSides.some(Boolean)) return;
    const next = allSides.map((all, i) => all && (data.groups[i]?.picks || []).length > 0);
    if (next.some((v, i) => v !== allSides[i])) onAllSides(next);
  }, [data]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!ready) {
    // what's missing: every operator is on the map (none picked), or one more is needed; the same picks as Filters
    let ask = "Pick two operators.";
    if (picked.length === 1) ask = "Pick one more operator.";
    return <div style={s.stack}><span style={ui.muted}>{ask}</span>{picker}</div>;
  }
  if (error) return <div style={s.stack}><div style={ui.alert}>{error}</div></div>;
  if (!data) return <div style={s.stack}><span style={ui.muted}>Loading…</span></div>;

  const groups = data.groups;
  const setSideAll = (i, all) => onAllSides(allSides.map((v, k) => {
    if (k === i) return all;
    return v;
  }));
  const toggleTool = t => {
    if (tool === t) onTool(null);
    else onTool(t);
  };

  return (
    <div style={s.stack}>
      {operators.map((op, i) => (
        <SideCard key={op.name} op={op} group={groups[i]} onRemove={id => onPicks(picks.filter(p => p !== id))}
          onAll={all => setSideAll(i, all)} onList={() => onMore(`Wells:${op.name}`)} />
      ))}
      <div style={s.toolRow}>
        <span style={ui.label}>Pick</span>
        <div style={s.seg} role="group" aria-label="Pick wells">
          <button type="button" aria-pressed={tool === "click"} style={styleIf(s.segBtn, tool === "click", s.segOn)}
            onClick={() => toggleTool("click")}><Icon as={MousePointerClick} />Click</button>
          <button type="button" aria-pressed={tool === "area"} style={styleIf(s.segBtn, tool === "area", s.segOn)}
            onClick={() => toggleTool("area")}><Icon as={Lasso} />Area</button>
        </div>
        {picks.length > 0 && <button type="button" style={ui.linkBtn} onClick={() => onPicks([])}>Clear</button>}
        <InfoTip label="Picking wells">
          Click wells or draw an area: each well joins its own operator's side, and a side shows only its picks once it
          has one. Click a picked well again to drop it. With no pick tool on, a click opens the well's details.
        </InfoTip>
      </div>
      <div style={s.rule} />
      <FigureTable operators={operators} rows={figureRows(groups, true)} delta />
      <PlaceLine place={data.place} operators={operators} groups={groups} />
      {onMore && <button type="button" style={s.open} onClick={() => onMore("aligned")}><Icon as={Maximize2} />Aligned & calendar</button>}
    </div>
  );
}

// One operator's side: its mark and name, All / Picked (only once it has picks) and its first picked wells as chips;
// a chip's name or "+n" opens the whole list in the window (onList), its × drops the well
function SideCard({ op, group, onRemove, onAll, onList }) {
  const picks = group.picks || [];
  const picked = group.scope === "picked";
  const shown = picks.slice(0, CHIPS_SHOWN);
  const hidden = picks.length - shown.length;
  // the list's button: how many more there are, or just "List" when every pick is shown
  let listLabel = "List";
  if (hidden > 0) listLabel = `+${hidden}`;
  return (
    <section style={s.side} aria-label={op.name}>
      <div style={s.sideHead}>
        <span style={markStyle(op.shape, op.colour, 12)} />
        <span style={s.sideName} title={op.name}>{op.name}</span>
        {picks.length > 0 && (
          <div style={s.seg} role="group" aria-label={`${op.name} wells`}>
            <button type="button" aria-pressed={!picked} style={styleIf(s.segBtn, !picked, s.segOn)}
              onClick={() => onAll(true)}>All</button>
            <button type="button" aria-pressed={picked} style={styleIf(s.segBtn, picked, s.segOn)}
              onClick={() => onAll(false)}>Picked {picks.length}</button>
          </div>
        )}
        {!picks.length && <span style={s.sideCount}>{whole(group.wells)} wells</span>}
      </div>
      {picks.length > 0 && (
        <div style={s.chips}>
          {shown.map(([id, label]) => (
            <span key={id} style={s.chip}>
              <button type="button" style={s.chipText} title={`${label}: show the picked wells`}
                onClick={onList}>{label}</button>
              <button type="button" style={s.chipX} onClick={() => onRemove(id)} aria-label={`Drop ${label}`}>
                <Icon as={X} size={12} />
              </button>
            </span>
          ))}
          <button type="button" style={s.more} onClick={onList} aria-label={`Show all ${picks.length} picked wells`}>
            {listLabel}<Icon as={ChevronRight} size={13} />
          </button>
        </div>
      )}
    </section>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 10, padding: "12px 14px 16px" },
  side: { display: "flex", flexDirection: "column", gap: 8, padding: "8px 10px", border: `1px solid ${C.line}`,
          borderRadius: R.panel },
  sideHead: { display: "flex", alignItems: "center", gap: 8, minWidth: 0 },
  sideName: { flex: 1, minWidth: 0, fontSize: 13, fontWeight: 600, color: C.text, overflow: "hidden", textOverflow: "ellipsis",
              whiteSpace: "nowrap" },
  sideCount: { fontSize: 12, color: C.muted, whiteSpace: "nowrap" },
  seg: { display: "inline-flex", flex: "none", border: `1px solid ${C.lineControl}`, borderRadius: R.control, overflow: "hidden" },
  segBtn: { display: "inline-flex", alignItems: "center", gap: 5, background: "transparent", color: C.textSoft, border: "none",
            borderRadius: 0, padding: "3px 9px", fontFamily: "inherit", fontSize: 12, cursor: "pointer", whiteSpace: "nowrap" },
  segOn: { background: C.text, color: C.onInk },
  chips: { display: "flex", flexWrap: "wrap", gap: 4 },
  chip: { display: "inline-flex", alignItems: "center", gap: 2, maxWidth: "100%", background: C.raised, borderRadius: R.chip,
          padding: "1px 2px 1px 7px", fontSize: 12, color: C.textSoft },
  chipText: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 150, background: "none",
              border: "none", padding: 0, color: "inherit", font: "inherit", cursor: "pointer", textAlign: "left" },
  chipX: { display: "inline-flex", background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 2 },
  more: { ...ui.linkBtn, fontSize: 12, gap: 1 },
  toolRow: { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" },
  rule: { borderTop: `1px solid ${C.line}` },
  open: { ...ui.button, padding: "7px 14px", alignSelf: "stretch" }
};
