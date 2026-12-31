import React, { useEffect, useRef, useState } from "react";
import { Search } from "lucide-react";
import { Filter } from "../components/layout/FilterBar";
import PageHeader from "../components/common/PageHeader";
import InfoTip from "../components/common/InfoTip";
import Icon from "../components/common/Icon";
import DownloadIcon from "../components/common/DownloadIcon";
import { ViewFrame } from "../components/layout/Frame";
import StatTiles from "../components/charts/StatTiles";
import { fileName } from "../components/tables/DataTable";
import { monthLabel } from "../components/charts/TimeSeriesChart";
import { whole } from "../utils/units";
import { PROVINCES } from "../constants/provinces";
import FacilityTable, { TYPE_COLOURS, saveFacilities } from "../components/facilities/FacilityTable";
import FacilityDetail from "../components/facilities/FacilityDetail";
import useMediaQuery from "../hooks/useMediaQuery";
import useRemembered from "../hooks/useRemembered";
import useSiteOperator, { shownIn } from "../hooks/useSiteOperator";
import OperatorSelect from "../components/common/OperatorSelect";
import { RATES, rateUnit } from "../utils/rate";
import { getIndustryFacilities, getIndustryFacility } from "../api/client";
import { C, R, ui, styleIf } from "../styles/theme";

// Facilities: every facility that produced, every operator's, ranked by its latest month (GET /industry/facilities:
// the first LIMIT rows for the province, the site's operator, asset type and search, with how many match); a row opens the facility in the
// same frame (GET /industry/facility). One screen on a desktop (the table scrolls inside), stacked on a phone.
const LIMIT = 300;
const SEARCH_WAIT_MS = 250;  // the search waits for a pause in typing

export default function FacilitiesPage({ status, dataVersion, onOperator, onShowOnMap }) {
  const phone = useMediaQuery("(max-width: 860px)");
  const wide = !phone;
  const [province, setProvince] = useRemembered("atlas.facilities.province", "All");
  const [rate, setRate] = useRemembered("atlas.facilities.rate", "day");
  const [type, setType] = useState("All");
  const [operator, setOperator] = useSiteOperator();  // the site's operator (hooks/useSiteOperator.js)
  const [query, setQuery] = useState("");
  const [words, setWords] = useState("");
  const [list, setList] = useState(null);
  const [listLoading, setListLoading] = useState(false);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    const wait = setTimeout(() => setWords(query.trim()), SEARCH_WAIT_MS);
    return () => clearTimeout(wait);
  }, [query]);

  // a remembered province or a type the data no longer has: back to All (no data, no option)
  let shownProvince = "All";
  if (list?.provinces.includes(province)) shownProvince = province;
  let shownType = "All";
  if (list?.types.includes(type)) shownType = type;
  // not among the province's operators: every operator, still chosen (no list yet: ask with it)
  // (a server from before 2026-12-31 sends no names: no picker)
  const names = list?.names || [];
  let shownOperator = operator;
  if (list) shownOperator = shownIn(names, operator);

  useEffect(() => {
    let live = true;
    const params = { rate, limit: LIMIT, q: words };
    if (province !== "All") params.province = province;
    if (type !== "All") params.type = type;
    if (shownOperator) params.operator = shownOperator;
    setListLoading(true);
    getIndustryFacilities(params)
      .then(data => { if (live) { setList(data); setError(null); } })
      .catch(e => { if (live) setError(e.message); })
      .finally(() => { if (live) setListLoading(false); });
    return () => { live = false; };
  }, [province, type, words, rate, shownOperator, dataVersion]);

  useEffect(() => {
    if (list && province !== "All" && !list.provinces.includes(province)) setProvince("All");
    if (list && type !== "All" && !list.types.includes(type)) setType("All");
  }, [list]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!openId) return undefined;
    let live = true;
    setDetailLoading(true);
    getIndustryFacility({ id: openId, rate })
      .then(data => { if (live) setDetail(data); })
      .catch(() => { if (live) setDetail(null); })
      .finally(() => { if (live) setDetailLoading(false); });
    return () => { live = false; };
  }, [openId, rate, dataVersion]);

  if (!status) return <div style={ui.page}><div style={ui.muted}>Loading…</div></div>;

  const unit = rateUnit(rate);
  const open = row => {
    setDetail(null);
    setOpenId(row.id);
  };
  const back = () => {
    setOpenId(null);
    setDetail(null);
  };

  let controls = <Filter label="Rate"><Chips label="Rate" options={RATES} value={rate} onChange={setRate} /></Filter>;
  if (!openId && names.length > 0) {
    controls = (
      <>
        <OperatorSelect targets={names.map(name => ({ name }))} value={shownOperator} onChange={setOperator} all
          labelClassName="filter-label" />
        {controls}
      </>
    );
  }
  if (!openId && list?.provinces.length > 1) {
    controls = (
      <>
        <Filter label="Province">
          <Chips label="Province" options={[["All", "All"], ...list.provinces.map(p => [p, PROVINCES[p] || p])]}
            value={shownProvince} onChange={setProvince} />
        </Filter>
        {controls}
      </>
    );
  }

  let body = null;
  if (openId) {
    body = (
      <FacilityDetail data={detail} unit={unit} waterUnit={rateUnit(rate, "m³")} wide={wide} loading={detailLoading}
        onBack={back} onOperator={onOperator} onShowOnMap={onShowOnMap} />
    );
  } else if (!list) {
    body = <div style={ui.muted}>Loading…</div>;
  } else {
    body = (
      <Ranked list={list} unit={unit} wide={wide} loading={listLoading} type={shownType} setType={setType}
        query={query} setQuery={setQuery} province={shownProvince} onOpen={open} onOperator={onOperator} />
    );
  }

  let pageStyle = s.pagePhone;
  if (wide) pageStyle = s.page;
  return (
    <ViewFrame full style={pageStyle}>
      <PageHeader band title="Facilities" sub={<Latest list={list} />}>{controls}</PageHeader>
      {error && <div style={ui.alert}>{error}</div>}
      {body}
    </ViewFrame>
  );
}

// the latest month: one when every province's is the same, else each province's
function Latest({ list }) {
  if (!list) return null;
  const months = Object.entries(list.latest);
  if (!months.length) return null;
  let text = months.map(([p, m]) => `${p} ${monthLabel(m)}`).join(" · ");
  if (new Set(months.map(([, m]) => m)).size === 1) text = monthLabel(months[0][1]);
  return (
    <span style={s.latest}>
      {text}
      <InfoTip label="About the ranking">
        Ranked by each facility's latest month; each province uses its own latest month. Share = of the province
        shown, every type. MoM / YoY = against the month before and the same month a year earlier. Wells = linked
        wells (AB / SK).
      </InfoTip>
    </span>
  );
}

function Ranked({ list, unit, wide, loading, type, setType, query, setQuery, province, onOpen, onOperator }) {
  const f = list.figures;
  const tiles = [
    { key: "producing", label: "Producing", value: whole(f.producing), sub: "facilities" },
    { key: "total", label: "Total", value: whole(f.total), sub: unit }
  ];
  if (f.top) tiles.push({ key: "top", label: "Top", value: f.top.label, text: true, sub: `${whole(f.top.latest)} ${unit}` });
  if (f.top10_share != null) tiles.push({ key: "top10", label: "Top 10", value: `${f.top10_share.toFixed(1)}%`, sub: "share" });
  const typeChips = [["All", "All"], ...list.types.map(t => [t, t])];
  let count = `${whole(list.matched)}`;
  if (list.matched > list.rows.length) count = `${whole(list.rows.length)} of ${whole(list.matched)}`;
  let opacity = 1;
  if (loading) opacity = 0.5;
  const file = fileName("facilities", province, type, list.latest[province] || Object.values(list.latest)[0]);

  let table = <div style={ui.muted}>No facilities match.</div>;
  if (list.rows.length) {
    table = (
      <Measured wide={wide} draw={h => (
        <FacilityTable rows={list.rows} unit={unit} height={h} onOpen={onOpen} onOperator={onOperator} />
      )} />
    );
  }
  return (
    <div style={{ ...styleIf(s.ranked, wide, s.rankedWide), opacity }}>
      <StatTiles segmented tiles={tiles} />
      <div style={s.toolbar}>
        {list.types.length > 1 && (
          <div style={s.chips} role="group" aria-label="Type">
            {typeChips.map(([key, text]) => (
              <button key={key} type="button" aria-pressed={type === key} onClick={() => setType(key)}
                style={styleIf(ui.chip, type === key, ui.chipOn)}>
                {key !== "All" && <span style={{ ...s.dot, background: TYPE_COLOURS[key] }} />}{text}
              </button>
            ))}
          </div>
        )}
        <span style={s.spacer} />
        <label style={s.search}>
          <Icon as={Search} size={14} />
          <input style={s.searchInput} value={query} onChange={e => setQuery(e.target.value)}
            placeholder="Name, ID, operator, area" aria-label="Search facilities" />
        </label>
        <span style={s.count}>{count}</span>
        <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.csv }} disabled={!list.rows.length}
          onClick={() => saveFacilities(file, list.rows, unit)}>
          <DownloadIcon />CSV
        </button>
      </div>
      {table}
    </div>
  );
}

// The table's box: as tall as what the page leaves on a desktop (measured), 520 px on a phone
function Measured({ wide, draw }) {
  const box = useRef(null);
  const [height, setHeight] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!wide || !el || typeof ResizeObserver === "undefined") return undefined;
    const watch = new ResizeObserver(() => setHeight(el.clientHeight));
    watch.observe(el);
    setHeight(el.clientHeight);
    return () => watch.disconnect();
  }, [wide]);
  if (!wide) return draw(520);
  return <div ref={box} style={s.fill}>{height > 0 && draw(height)}</div>;
}

function Chips({ label, options, value, onChange }) {
  return (
    <div style={s.chips} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          style={styleIf(ui.chip, value === key, ui.chipOn)}>{text}</button>
      ))}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", display: "flex", flexDirection: "column", gap: 12,
          boxSizing: "border-box" },
  pagePhone: { display: "flex", flexDirection: "column", gap: 12, paddingBottom: 20 },
  latest: { display: "inline-flex", alignItems: "center", gap: 6 },
  ranked: { display: "flex", flexDirection: "column", gap: 12 },
  rankedWide: { flex: 1, minHeight: 0, paddingBottom: 16 },
  toolbar: { display: "flex", alignItems: "center", gap: "8px 12px", flexWrap: "wrap", flex: "none" },
  chips: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 },
  dot: { width: 8, height: 8, borderRadius: 2, flex: "none", display: "inline-block" },
  spacer: { flex: 1 },
  search: { display: "flex", alignItems: "center", gap: 6, padding: "0 10px", height: 32, width: 280, maxWidth: "100%",
            boxSizing: "border-box", background: C.input, border: `1px solid ${C.line}`, borderRadius: R.control,
            color: C.muted },
  searchInput: { flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: C.text,
                 fontFamily: "inherit", fontSize: 13 },
  count: { fontSize: 12.5, color: C.muted, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" },
  csv: { padding: "6px 12px", fontSize: 13 },
  fill: { flex: 1, minHeight: 0 }
};
