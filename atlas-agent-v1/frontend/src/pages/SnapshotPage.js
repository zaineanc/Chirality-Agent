import React, { useEffect, useState } from "react";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/data/StatTiles";
import { monthLabel } from "../components/data/TimeSeriesChart";
import { PROVINCES } from "../components/data/views";
import { whole, signedPct } from "../components/data/units";
import { Chips } from "../components/benchmark/BenchmarkControls";
import { ProductionPanel, TopPanel, MoversPanel, TransfersPanel, LandPanel } from "../components/snapshot/SnapshotPanels";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { RATES } from "../utils/rate";
import { getSnapshot } from "../api/client";
import { ui } from "../styles/theme";

// Snapshot: the whole industry at a glance (GET /industry/snapshot; design docs/superpowers/specs/2026-12-04-research-
// pages-design.md): figures by province, production by province over 24 months, the top operators, the year's movers,
// the latest transfers and the next land sales. Province and rate are asked of the backend (each province uses its own
// latest month, which the page can't add up itself). One screen on a desktop (App's fixed pages); a phone stacks.

export default function SnapshotPage({ status, dataVersion, onOperator }) {
  const [province, setProvince] = useRemembered("atlas.snapshot.province", "All");
  const [rate, setRate] = useRemembered("atlas.snapshot.rate", "day");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const phone = useMediaQuery("(max-width: 860px)");
  const wide = !phone;

  useEffect(() => {
    if (!status) return undefined;
    let live = true;
    setLoading(true);
    getSnapshot({ province, rate })
      .then(d => { if (live) { setData(d); setError(""); } })
      .catch(e => {
        if (!live) return;
        // a remembered province without data (no data, no option): back to All
        if (province !== "All") setProvince("All");
        else setError(e.message || String(e));
      })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [status, dataVersion, province, rate]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const provinces = data?.provinces || [];
  let provinceChips = null;
  if (provinces.length > 1) {
    provinceChips = <Chips label="Province" options={["All", ...provinces].map(p => [p, PROVINCES[p] || p])} value={province}
      onChange={setProvince} />;
  }
  let sub = "";
  const all = data?.figures?.[0];
  if (all) sub = monthLabel(all.month);

  let body = null;
  if (error) {
    body = <div style={ui.alert}>{error}</div>;
  } else if (!data) {
    body = <div style={ui.muted}>Loading…</div>;
  } else if (!data.figures.length) {
    body = <div style={ui.muted}>No production data yet.</div>;
  } else {
    body = <Board data={data} wide={wide} dim={loading} onOperator={onOperator} />;
  }

  let pageStyle = s.page;
  if (phone) pageStyle = s.pagePhone;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Snapshot" sub={sub}>
        {provinceChips}
        <div style={s.rate}>
          <Chips label="Rate" options={RATES} value={rate} onChange={setRate} />
          <InfoTip label="About the rate">Petrinex reports monthly totals: daily = month total ÷ days in month.</InfoTip>
        </div>
      </PageHeader>
      {body}
    </ViewFrame>
  );
}

// The panels below the figures: the chart and the top operators, then those of the movers, transfers and land sales
// that have data, sharing the row
function Board({ data, wide, dim, onOperator }) {
  const lower = [];
  if (data.gains.length || data.declines.length) lower.push("movers");
  if (data.transfers.length) lower.push("transfers");
  if (data.land_sales.length) lower.push("land");
  let boardStyle = s.boardPhone;
  if (wide) {
    let rows = '"chart chart chart chart chart chart chart top top top top top"';
    let template = "minmax(0, 1fr)";
    if (lower.length) {
      const span = 12 / lower.length;
      rows += ` "${lower.flatMap(name => Array(span).fill(name)).join(" ")}"`;
      template = "minmax(0, 1.2fr) minmax(0, 1fr)";
    }
    boardStyle = { ...s.board, gridTemplateAreas: rows, gridTemplateRows: template };
  }
  let opacity = 1;
  if (dim) opacity = 0.5;
  return (
    <>
      <div style={{ ...s.figures, opacity }}><StatTiles segmented tiles={tilesOf(data)} /></div>
      <div style={{ ...boardStyle, opacity }}>
        <ProductionPanel data={data} wide={wide} />
        <TopPanel data={data} wide={wide} onOperator={onOperator} />
        {lower.includes("movers") && <MoversPanel data={data} wide={wide} onOperator={onOperator} />}
        {lower.includes("transfers") && <TransfersPanel data={data} wide={wide} onOperator={onOperator} />}
        {lower.includes("land") && <LandPanel data={data} wide={wide} />}
      </div>
    </>
  );
}

// "MoM +1.2% · YoY -3.4%" (the changes there are)
function changes(f) {
  const parts = [];
  if (f.mom != null) parts.push(`MoM ${signedPct(f.mom)}`);
  if (f.yoy != null) parts.push(`YoY ${signedPct(f.yoy)}`);
  return parts.join(" · ");
}

// The figures: every province's latest month (with All first when several), else the one province's figure with its
// MoM and YoY as change tiles; then the operators reporting
function tilesOf(data) {
  const { figures, unit } = data;
  const tiles = [];
  if (figures.length > 1) {
    for (const f of figures) {
      let label = PROVINCES[f.province] || f.province;
      if (f.province === "All") label = "Total";
      const sub = [unit, changes(f)].filter(Boolean).join(" · ");
      tiles.push({ key: f.province, label, value: whole(f.value), sub });
    }
  } else {
    const f = figures[0];
    tiles.push({ key: f.province, label: PROVINCES[f.province] || f.province, value: whole(f.value), sub: unit });
    tiles.push({ key: "mom", label: "MoM", change: { pct: f.mom }, sub: monthLabel(f.month) });
    tiles.push({ key: "yoy", label: "YoY", change: { pct: f.yoy } });
  }
  const first = figures[0];
  tiles.push({ key: "operators", label: "Operators", value: whole(first.operators), sub: monthLabel(first.month) });
  return tiles;
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12 },
  rate: { display: "flex", alignItems: "center", gap: 6 },
  figures: { flex: "none", transition: "opacity 120ms" },
  board: { flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "repeat(12, minmax(0, 1fr))", gap: 12,
           transition: "opacity 120ms" },
  boardPhone: { display: "flex", flexDirection: "column", gap: 12, transition: "opacity 120ms" }
};
