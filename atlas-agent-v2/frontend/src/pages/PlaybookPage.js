import React, { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import PageHeader from "../components/common/PageHeader";
import { Filter } from "../components/layout/FilterBar";
import { ViewFrame } from "../components/layout/Frame";
import InfoTip from "../components/common/InfoTip";
import Chips from "../components/common/Chips";
import Badge from "../components/common/Badge";
import Button from "../components/common/Button";
import Icon from "../components/common/Icon";
import SearchSelect from "../components/benchmark/SearchSelect";
import { FigureList } from "../components/charts/StatTiles";
import { PanelHead, panelStyle } from "../components/areas/AreaDetail";
import { PROVINCES } from "../constants/provinces";
import useRemembered from "../hooks/useRemembered";
import useMediaQuery from "../hooks/useMediaQuery";
import { getPlaybook } from "../api/client";
import { whole } from "../utils/units";
import { C, ui, styleIf } from "../styles/theme";

// The Montney playbook's hub (pages/playbook.py; docs/projects/jip/README.md): for one formation and province, how far
// the loaded public data goes for each use case (counts of loaded rows, Observed), a button into the page that answers
// it today, the view still to build, and the gaps the data shows. Every formation works; Montney is the first pick.
const PROVINCE_OPTIONS = [["All", "All"], ["AB", PROVINCES.AB], ["BC", PROVINCES.BC]];
const CASE_NUMBERS = { production: "1", water: "2", chemistry: "3", change: "4" };

export default function PlaybookPage({ dataVersion }) {
  const wide = !useMediaQuery("(max-width: 860px)");
  const [formation, setFormation] = useRemembered("atlas.playbook.formation", "5000");
  const [province, setProvince] = useRemembered("atlas.playbook.province", "All");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let live = true;
    setError(null);
    const params = { formation };
    if (province !== "All") params.province = province;
    getPlaybook(params)
      .then(d => { if (live) setData(d); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [formation, province, dataVersion]);

  let body = <div style={ui.muted}>Loading…</div>;
  if (error) body = <div style={ui.alert}>{error}</div>;
  else if (data) {
    body = (
      <>
        <div style={styleIf(s.cases, wide, s.casesWide)}>
          {data.cases.map(c => <CasePanel key={c.key} c={c} />)}
        </div>
        {data.gaps.length > 0 && <Gaps gaps={data.gaps} />}
      </>
    );
  }

  let formationName = null;
  if (data) formationName = data.formations.find(f => f[0] === data.formation)?.[1];
  return (
    <ViewFrame full style={s.page}>
      <PageHeader band title="Playbook" sub={formationName} actions={(
        <InfoTip label="About the playbook">
          Each use case's coverage in the loaded public data: counts of rows (Observed). Alberta wells carry no
          formation in Atlas, so Alberta figures cover every formation. Planned: views still to build.
        </InfoTip>
      )}>
        {data && data.formations.length > 0 && (
          <SearchSelect label="Formation" value={data.formation} onChange={setFormation} width={200}
            placeholder="Formation" options={data.formations} />
        )}
        <Filter label="Province">
          <Chips label="Province" options={PROVINCE_OPTIONS} value={province} onChange={setProvince} />
        </Filter>
      </PageHeader>
      {body}
    </ViewFrame>
  );
}

// One use case: its figures, its label, the page that answers it today and the view still to build
function CasePanel({ c }) {
  const tiles = c.figures.map(f => ({ key: f.key, label: f.label, value: figureText(f.value), sub: f.sub }));
  const actions = (
    <span style={s.actions}>
      <Badge>{c.label}</Badge>
      {c.planned && <Badge variant="warning">Planned: {c.planned}</Badge>}
      {c.view && (
        <Button variant="secondary" style={s.open} onClick={() => open(c.view)}>
          {PAGE_NAMES[c.view.page]}<Icon as={ArrowRight} />
        </Button>
      )}
    </span>
  );
  return (
    <section style={panelStyle} aria-label={c.title}>
      <PanelHead title={<span style={s.title}>{`${CASE_NUMBERS[c.key]} · ${c.title}`}</span>} actions={actions} />
      <FigureList tiles={tiles} />
    </section>
  );
}

const PAGE_NAMES = { benchmarks: "Benchmarks", water: "Water" };

// The page that answers a use case, its filters in the address (each page reads its own)
function open(view) {
  const query = new URLSearchParams(view.query || {}).toString();
  let hash = `#/${view.page}`;
  if (query) hash = `${hash}?${query}`;
  window.location.hash = hash;
}

function figureText(value) {
  if (typeof value === "number") return whole(value);
  return value;
}

// What the data shows is missing, and who has it
function Gaps({ gaps }) {
  return (
    <section style={panelStyle} aria-label="Gaps">
      <PanelHead title="Gaps" count={gaps.length} />
      <div style={s.tableBox}>
        <table className="atlas-table" style={s.table}>
          <thead>
            <tr><th style={s.th}>Missing</th><th style={s.th}>Case</th><th style={s.thNum}>Wells</th>
              <th style={s.th}>Who has it</th></tr>
          </thead>
          <tbody>
            {gaps.map(g => (
              <tr key={g.key}>
                <td style={s.td}>{g.item}</td>
                <td style={s.td}>{g.case}</td>
                <td style={s.tdNum}>{whole(g.count)}</td>
                <td style={s.tdSoft}>{g.who}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const s = {
  page: { display: "flex", flexDirection: "column", gap: 12 },
  cases: { display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 12 },
  casesWide: { gridTemplateColumns: "repeat(2, minmax(0, 1fr))" },
  // the title stays whole on a phone; the badges wrap beside it
  title: { whiteSpace: "nowrap" },
  actions: { display: "inline-flex", alignItems: "center", justifyContent: "flex-end", gap: 8, flexWrap: "wrap", minWidth: 0 },
  open: { padding: "4px 10px" },
  tableBox: { overflowX: "auto", minWidth: 0 },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: { textAlign: "left", color: C.muted, fontWeight: 500, padding: "4px 8px" },
  thNum: { textAlign: "right", color: C.muted, fontWeight: 500, padding: "4px 8px" },
  td: { padding: "6px 8px", color: C.text },
  tdSoft: { padding: "6px 8px", color: C.textSoft },
  tdNum: { padding: "6px 8px", color: C.text, textAlign: "right", fontVariantNumeric: "tabular-nums" }
};
