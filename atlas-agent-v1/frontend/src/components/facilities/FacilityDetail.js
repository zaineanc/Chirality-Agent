import React, { useCallback, useRef, useState } from "react";
import { ChevronLeft, MapPin } from "lucide-react";
import Icon from "../common/Icon";
import StatTiles from "../data/StatTiles";
import TimeSeriesChart, { monthLabel } from "../data/TimeSeriesChart";
import { TYPE_COLOURS, Operator } from "./FacilityTable";
import { C, R, ui, styleIf } from "../../styles/theme";
import { whole, compact, BLUE, ORANGE, AQUA } from "../data/units";

// One facility on the Facilities page (GET /industry/facility): "‹ Facilities" back, its name and type, Show on map;
// the figures strip; production by product (oil, condensate, gas as boe; stacked) beside its facts. Wide: the chart
// fills the height left; phone: stacked, the chart 260 px.
const PRODUCT_COLOURS = { oil: BLUE, condensate: AQUA, gas: ORANGE };
const PROVINCE_NAMES = { AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };

export default function FacilityDetail({ data, unit, waterUnit, wide, loading, onBack, onOperator, onShowOnMap }) {
  const back = (
    <button type="button" style={ui.linkBtn} onClick={onBack}><Icon as={ChevronLeft} />Facilities</button>
  );
  if (!data) {
    let text = "Loading…";
    if (!loading) text = "No production for this facility.";
    return <div style={s.stack}>{back}<div style={ui.muted}>{text}</div></div>;
  }
  const f = data.facility;
  const fig = data.figures;
  const series = data.series.map(x => ({ ...x, color: PRODUCT_COLOURS[x.key] }));
  const tiles = [
    { key: "latest", label: "Latest", value: formatNumber(fig.latest), sub: `${unit} · ${monthLabel(fig.month)}` },
    { key: "mom", label: "MoM", change: { pct: fig.mom } },
    { key: "yoy", label: "YoY", change: { pct: fig.yoy } }
  ];
  if (fig.share != null) tiles.push({ key: "share", label: "Share", value: `${fig.share.toFixed(2)}%`, sub: f.province });
  if (fig.rank != null) tiles.push({ key: "rank", label: "Rank", value: `#${whole(fig.rank)}`, sub: `of ${whole(fig.of)} in ${f.province}` });
  if (fig.water > 0) tiles.push({ key: "water", label: "Water", value: formatNumber(fig.water), sub: waterUnit });

  let showOnMap = null;
  if (onShowOnMap && f.lat != null && f.lon != null) {
    showOnMap = () => {
      let targets = [];
      if (f.target) targets = [f.target];
      onShowOnMap({ targets, province: f.province, pick: { kind: "facility", id: f.id, lat: f.lat, lon: f.lon } });
    };
  }
  let bodyStyle = s.bodyPhone;
  if (wide) bodyStyle = s.body;
  let opacity = 1;
  if (loading) opacity = 0.5;
  return (
    <div style={{ ...styleFor(wide), opacity }}>
      <div style={s.head}>
        {back}
        <span style={{ ...s.dot, background: TYPE_COLOURS[f.type] || TYPE_COLOURS.Other }} />
        <h2 style={s.name} title={f.label}>{f.label}</h2>
        <span style={s.sub}>{f.subtype}</span>
        <span style={s.spacer} />
        {showOnMap && (
          <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.mapBtn }} onClick={showOnMap}>
            <Icon as={MapPin} />Show on map
          </button>
        )}
      </div>
      <StatTiles segmented tiles={tiles} />
      <div style={bodyStyle}>
        <section style={styleIf(s.panel, wide, s.chartPanel)} aria-label="Production">
          <div style={s.panelHead}>
            <h3 style={s.title}>Production</h3>
            <span style={s.spacer} />
            {series.map(x => (
              <span key={x.key} style={s.legendItem}><span style={{ ...s.swatch, background: x.color }} />{x.label}</span>
            ))}
          </div>
          <Fill fixed={!wide} draw={h => (
            <TimeSeriesChart months={data.months} series={series} unit={unit} formatValue={whole} formatEnd={compact}
              yTitle={`Prod. (${unit})`} height={h} kind="stack" />
          )} />
        </section>
        <aside style={styleIf(s.panel, wide, s.factsPanel)} aria-label="Facts">
          <h3 style={s.title}>Facts</h3>
          <dl style={s.facts}>
            <Fact name="ID" value={f.id} />
            <Fact name="Operator" value={<Operator row={f} onOperator={onOperator} />} />
            <Previous operators={data.operators} current={f.operator} onOperator={onOperator} />
            <Fact name="Type" value={f.type} />
            <Fact name="Subtype" value={f.subtype} />
            <Fact name="Area" value={f.area} />
            <Fact name="Location" value={f.location} />
            <Fact name="Province" value={PROVINCE_NAMES[f.province] || f.province} />
            <Fact name="Wells" value={formatNumber(f.wells)} />
            <Fact name="Since" value={monthLabel(fig.first)} />
          </dl>
        </aside>
      </div>
    </div>
  );
}

function styleFor(wide) {
  if (wide) return s.stackWide;
  return s.stack;
}

function Fact({ name, value }) {
  if (value == null || value === "") return null;
  return (
    <>
      <dt style={s.dt}>{name}</dt>
      <dd style={s.dd}>{value}</dd>
    </>
  );
}

// the operators before today's (a facility that changed hands), each with its months
function Previous({ operators, current, onOperator }) {
  const before = (operators || []).filter(o => o.operator !== current);
  if (!before.length) return null;
  return (
    <Fact name="Previous" value={
      <span style={s.previous}>
        {before.map(o => (
          <span key={`${o.operator}-${o.first}`}>
            <Operator row={o} onOperator={onOperator} style={s.inline} />
            <span style={s.months}> {monthLabel(o.first)} – {monthLabel(o.last)}</span>
          </span>
        ))}
      </span>
    } />
  );
}

// A box as tall as its flex share (`draw(height)`); a fixed 260 px on a phone
function Fill({ fixed, draw }) {
  const [boxHeight, setBoxHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBoxHeight(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(260);
  return <div ref={ref} style={s.fill}>{boxHeight > 100 && draw(boxHeight)}</div>;
}

function formatNumber(v) {
  if (v == null) return "—";
  return whole(v);
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 12 },
  stackWide: { display: "flex", flexDirection: "column", gap: 12, flex: 1, minHeight: 0, paddingBottom: 16 },
  head: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", flex: "none", minWidth: 0 },
  name: { margin: 0, fontSize: 18, fontWeight: 600, color: C.text, minWidth: 0, overflow: "hidden",
          textOverflow: "ellipsis", whiteSpace: "nowrap" },
  sub: { fontSize: 13, color: C.muted },
  spacer: { flex: 1 },
  mapBtn: { padding: "6px 12px", fontSize: 13 },
  dot: { width: 10, height: 10, borderRadius: 2, flex: "none", display: "inline-block" },
  body: { flex: 1, minHeight: 0, display: "flex", gap: 12 },
  bodyPhone: { display: "flex", flexDirection: "column", gap: 12 },
  panel: { display: "flex", flexDirection: "column", gap: 8, padding: "12px 14px", background: C.surface,
           border: `1px solid ${C.line}`, borderRadius: R.panel, minWidth: 0, boxSizing: "border-box" },
  chartPanel: { flex: 1, minHeight: 0 },
  factsPanel: { flex: "0 0 320px", minHeight: 0, overflow: "auto" },
  panelHead: { display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", flex: "none" },
  title: { margin: 0, fontSize: 14, fontWeight: 600, color: C.text },
  legendItem: { display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: C.textSoft },
  swatch: { width: 10, height: 10, borderRadius: 2, flex: "none" },
  fill: { flex: 1, minHeight: 0 },
  facts: { display: "grid", gridTemplateColumns: "88px minmax(0, 1fr)", gap: "8px 12px", margin: 0, fontSize: 13 },
  dt: { color: C.muted },
  dd: { margin: 0, color: C.text, overflowWrap: "anywhere" },
  previous: { display: "flex", flexDirection: "column", gap: 4 },
  inline: { display: "inline" },
  months: { color: C.muted, fontSize: 12 }
};
