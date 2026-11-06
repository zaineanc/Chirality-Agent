import React from "react";
import Sparkline from "../data/Sparkline";
import { Panel } from "./DetailPanel";
import { STATUS } from "../../constants/map";
import { C, ui } from "../../styles/theme";
import { Download, Table2, X } from "lucide-react";
import Icon from "../common/Icon";
import { monthAtRate, rateUnit } from "../../utils/rate";

// The right-hand panel for a selection (several clicked points and/or drawn areas): their combined numbers from
// POST /map/selection, each point counted once, and the export of its wells and monthly totals.
const num = (v, digits = 0) => (v == null ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits }));

// `inNav`: inside the side navbar's Selection panel, which has its own title and close button: no title or × here (×
// cleared the selection), a Clear selection button instead
export default function SelectionPanel({ result, loading, error, counts, onExport, exporting, onClear, onMore, onTable,
                                         inNav = false, rate = "day" }) {
  const unit = rateUnit(rate);
  const sub = [counts.shapes && `${counts.shapes} area${counts.shapes > 1 ? "s" : ""}`,
               counts.points && `${counts.points} point${counts.points > 1 ? "s" : ""}`].filter(Boolean).join(" · ");
  const title = inNav ? null : "Selection";
  const close = inNav ? null : onClear;
  const clearButton = inNav && (
    <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, marginTop: 8 }} onClick={onClear}>
      <Icon as={X} />Clear selection</button>
  );
  if (error) return <Panel title={title} sub={sub} onClose={close}><div style={ui.alert}>{error}</div>{clearButton}</Panel>;
  if (!result) return <Panel title={title} sub={sub} onClose={close}><div style={ui.muted}>Loading…</div>{clearButton}</Panel>;
  const t = result.totals;
  const m = result.monthly;
  return (
    <Panel title={title} sub={sub} onClose={close} onMore={onMore}>
      <div style={{ ...s.figures, opacity: loading ? 0.5 : 1 }}>
        <Figure label="Wells" value={num(t.wells)} />
        <Figure label="Facilities" value={num(t.facilities)} />
        <Figure label={`${unit} · ${result.latest_month}`} value={num(monthAtRate(t.boe_day_latest, result.latest_month, rate))} />
        <Figure label="Inactive / dormant wells" value={num(t.dormant)} />
        <Figure label="Incidents, 5 years" value={num(t.incidents_5y)} />
        <Figure label="Operator changes since 2022" value={num(t.moves_since_2022)} />
        {t.pipeline_km > 0 && <Figure label="Pipelines, km" value={num(t.pipeline_km, 1)} />}
      </div>
      {result.pipelines.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Pipelines by type, km</span>
          {result.pipelines.map(([kind, km]) => (
            <div key={kind} style={s.row}><span style={s.name}>{kind}</span><span style={s.value}>{num(km, 1)}</span></div>
          ))}
        </div>
      )}
      {result.land?.titles > 0 && <Land land={result.land} />}
      {t.wells > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Wells by status</span>
          {STATUS.filter(([k]) => t.by_status[k]).map(([k, label, c]) => (
            <div key={k} style={s.row}>
              <span style={{ ...s.dot, background: c }} aria-hidden="true" /><span style={s.name}>{label}</span>
              <span style={s.value}>{num(t.by_status[k])}</span>
            </div>
          ))}
        </div>
      )}
      {m.months.length > 1 && (
        <div style={s.block}>
          <span style={ui.label}>Production, {unit}</span>
          <Sparkline values={m.boe_day.map((v, i) => monthAtRate(v, m.months[i], rate))} months={m.months} width={300} height={44}
            format={v => `${num(v)} ${unit}`} />
        </div>
      )}
      {result.operators.length > 0 && (
        <div style={s.block}>
          <span style={ui.label}>Operators, share of boe (last 12 months)</span>
          {result.operators.slice(0, 8).map(([ba, name, share]) => (
            <div key={ba} style={s.share}>
              <div style={s.row}><span style={s.name}>{name}</span><span style={s.value}>{(share * 100).toFixed(1)}%</span></div>
              <div style={s.track}><div style={{ ...s.bar, width: `${Math.max(share * 100, 0.5)}%` }} /></div>
            </div>
          ))}
          {result.operators.length > 8 && <span style={ui.muted}>+{result.operators.length - 8} more</span>}
        </div>
      )}
      {result.shapes.length > 1 && (
        <div style={s.block}>
          <span style={ui.label}>By area</span>
          {result.shapes.map((a, i) => (
            <div key={i} style={s.row}>
              <span style={s.name}>Area {i + 1}</span>
              <span style={s.value}>{num(a.wells)} wells · {num(monthAtRate(a.boe_day_latest, result.latest_month, rate))} {unit}</span>
            </div>
          ))}
        </div>
      )}
      <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...(exporting ? ui.buttonDisabled : {}) }}
        disabled={exporting} onClick={onExport}><Icon as={Download} />{exporting ? "Exporting…" : "Export selection (CSV)"}</button>
      {onTable && <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, marginTop: 8 }} onClick={onTable}>
        <Icon as={Table2} />Show in table</button>}
      {clearButton}
    </Panel>
  );
}

// The active BC petroleum and natural gas titles with land in the drawn areas: hectares by holder (each holder's share of
// each title)
function Land({ land }) {
  return (
    <div style={s.block}>
      <span style={ui.label}>Land (PNG titles)</span>
      <div style={s.figures}>
        <Figure label="Titles" value={num(land.titles)} />
        <Figure label="Hectares" value={num(land.area_ha)} />
        <Figure label="First term ends within a year" value={num(land.expiring)} />
        <Figure label="Titles without wells" value={num(land.no_wells)} />
      </div>
      {land.holders.map(([name, ha, share]) => (
        <div key={name} style={s.share}>
          <div style={s.row}><span style={s.name}>{name}</span><span style={s.value}>{num(ha)} ha · {(share * 100).toFixed(1)}%</span></div>
          <div style={s.track}><div style={{ ...s.bar, width: `${Math.max(share * 100, 0.5)}%` }} /></div>
        </div>
      ))}
      {land.more_holders > 0 && <span style={ui.muted}>+{land.more_holders} more</span>}
    </div>
  );
}

function Figure({ label, value }) {
  return (
    <div style={s.figure}>
      <span style={s.figureValue}>{value}</span>
      <span style={s.figureLabel}>{label}</span>
    </div>
  );
}

const s = {
  figures: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px 12px" },
  figure: { display: "flex", flexDirection: "column", gap: 2 },
  figureValue: { fontSize: 20, fontWeight: 700, color: C.text, fontVariantNumeric: "tabular-nums" },
  figureLabel: { fontSize: 12, color: C.muted },
  block: { display: "flex", flexDirection: "column", gap: 4 },
  row: { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: C.textSoft },
  dot: { width: 10, height: 10, borderRadius: "50%", flex: "none" },
  name: { flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  value: { color: C.text, fontVariantNumeric: "tabular-nums" },
  share: { display: "flex", flexDirection: "column", gap: 2 },
  track: { height: 4, background: C.header },
  bar: { height: 4, background: C.gold }
};
