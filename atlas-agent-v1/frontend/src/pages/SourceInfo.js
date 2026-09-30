import React from "react";
import Card from "../components/common/Card";
import SourceCard from "../components/sources/SourceCard";
import { SOURCES, NOT_COVERED } from "../constants/sources";
import { C, ui } from "../styles/theme";

// What Atlas is, and the public data sources it is built on
export default function SourceInfo() {
  return (
    <div style={ui.page}>
      <Card title="About Atlas">
        <p style={s.lead}>
          Atlas is Chirality Research's internal tool for researching oil and gas operators in Alberta. It downloads
          public data from Petrinex, the Alberta Energy Regulator (AER), Environment and Climate Change Canada and
          the Government of Canada's grants disclosure into a database and turns it into two things:
        </p>
        <ul style={s.list}>
          <li><b style={s.strong}>Operator reports</b>: source-cited profiles of up to 2 operators from our target
            list (production, oil/gas weighting, facilities, water handling, flaring and venting, reported emissions,
            wells and integrity record, federally funded projects) and which of them to approach first, emailed or
            shown in the control panel.</li>
          <li><b style={s.strong}>The operator summary</b>: one row per operator that reports volumes to Petrinex,
            with totals from every source, exported as a CSV from the control panel.</li>
        </ul>
        <p style={s.text}>
          Every number is calculated by Atlas from the data, not by the AI. The AI writes the report around those
          numbers in a single request and cites every fact to its source; our own notes (company profile, target
          list) guide it but are never cited as sources. Coverage is Alberta only, and the data is updated when
          someone runs <i>Update data</i> in the control panel.
        </p>
      </Card>

      <h2 style={s.heading}>Data sources</h2>
      <div style={s.grid}>
        {SOURCES.map(source => <SourceCard key={source.name} source={source} />)}
      </div>

      <Card title="Not in the data yet">
        <p style={s.text}>Reports list these under Data gaps. The sources planned to fill them:</p>
        <dl style={s.gaps}>
          {NOT_COVERED.map(gap => (
            <React.Fragment key={gap.variable}>
              <dt style={s.gapTerm}>{gap.variable}</dt>
              <dd style={s.gapValue}>{gap.from}</dd>
            </React.Fragment>
          ))}
        </dl>
      </Card>
    </div>
  );
}

const s = {
  lead: { margin: "0 0 8px", fontSize: 16, color: C.text, lineHeight: 1.55 },
  text: { margin: "0 0 10px", fontSize: 15, color: C.textSoft, lineHeight: 1.55 },
  list: { margin: "0 0 12px", paddingLeft: 20, fontSize: 15, color: C.textSoft, lineHeight: 1.55 },
  strong: { color: C.text },
  note: { ...ui.muted, margin: 0 },
  heading: { ...ui.cardTitle, fontSize: 18, margin: "8px 0 0" },
  grid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(420px, 100%), 1fr))", gap: 16 },
  gaps: { display: "grid", gridTemplateColumns: "minmax(180px, 280px) 1fr", gap: "8px 16px", margin: 0, fontSize: 14 },
  gapTerm: { color: C.text, fontWeight: 700 },
  gapValue: { margin: 0, color: C.textSoft }
};
