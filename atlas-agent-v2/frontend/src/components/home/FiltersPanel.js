import React from "react";
import { OperatorPicker, FormationPicker, FieldPicker, StepThrough, TickPicker } from "../map/MapPicker";
import RateFilter from "../map/RateFilter";
import DataFilter from "../map/DataFilter";
import SearchBox from "../map/SearchBox";
import Icon from "../common/Icon";
import { Lasso, MousePointer2, RotateCcw, X } from "lucide-react";
import { OPERATOR_COLOURS, FACILITY_STATUS, PIPELINE_STATUS } from "../../constants/map";
import { C, ui, styleIf } from "../../styles/theme";
import { MAP_PROVINCES, MAP_TARGETS } from "./mapDefaults";

// The Map page's Filters panel (HomePage.js holds every value and setter): whose and where (operators, province,
// search), what is shown (each layer's statuses, formation, field, rate, data), then how to work with them (select,
// step through the filtered points, clear filters); stacked for the side panel
export default function FiltersPanel({
  activeFilters, filtered, clearFilters, targets, pickedTargets, pickOperators, mapProvince, setMapProvince,
  provinceHasData, show, counts, facilityStatuses, setFacilityStatuses, pipelineStatuses, setPipelineStatuses,
  summary, formation, setFormation, field, setField, rateRange, setRateRange, top, setTop, rate, setRate, dataKinds,
  setDataKinds, target, demoSearch, onSearch, drawing, setDrawing, selecting, clear, stepTotal, stepAt, stepNoun,
  stepBusy, stepBy
}) {
  // A status picker in Filters: only the groups the map has (count above 0; all while the counts load), none when it
  // has none. The ticks of the groups left out stay as they are, and every group shown ticked = every group ticked.
  const statusPicker = (label, groups, byGroup, chosen, setChosen) => {
    let shown = groups;
    if (byGroup && Object.keys(byGroup).length) shown = groups.filter(([k]) => byGroup[k] > 0);
    if (!shown.length) return null;
    const keys = shown.map(([k]) => k);
    const hidden = [...chosen].filter(k => !keys.includes(k));
    const onTick = v => {
      if (v.length === keys.length) setChosen(new Set(groups.map(([k]) => k)));
      else setChosen(new Set([...v, ...hidden]));
    };
    return (
      <TickPicker label={label} plural="Statuses" value={[...chosen].filter(k => keys.includes(k))} least={1}
        onChange={onTick}
        options={shown.map(([key, l]) => ({ value: key, label: l, count: byGroup?.[key] || 0 }))} />
    );
  };
  const facilityPicker = statusPicker("Facility status", FACILITY_STATUS, counts.facility_status, facilityStatuses, setFacilityStatuses);
  const pipelinePicker = statusPicker("Pipeline status", PIPELINE_STATUS, counts.pipeline_status, pipelineStatuses, setPipelineStatuses);
  let changesNote = "No changes";
  if (activeFilters) changesNote = `${activeFilters} changed`;
  let defaultsStyle = { ...ui.chip };
  if (!filtered) defaultsStyle = { ...ui.chip, ...s.off };  // nothing to put back: the button looks off
  return (
    <div style={s.stack}>
      <div style={s.resetRow}>
        <span style={ui.muted}>{changesNote}</span>
        <button type="button" onClick={clearFilters} disabled={!filtered} style={defaultsStyle}>
          <Icon as={RotateCcw} />Defaults</button>
      </div>
      <div style={s.field}><span style={ui.label}>Operators</span>
        <OperatorPicker targets={targets} value={pickedTargets} onChange={pickOperators} max={MAP_TARGETS}
          colours={OPERATOR_COLOURS} province={mapProvince} /></div>
      <label style={s.field}><span style={ui.label}>Province</span>
        <select style={s.select} value={mapProvince || ""} aria-label="Province" onChange={e => setMapProvince(e.target.value || null)}>
          {MAP_PROVINCES.filter(([code]) => provinceHasData(code)).map(([code, label]) => (
            <option key={label} value={code || ""}>{label}</option>
          ))}
        </select></label>
      {show.facilities && facilityPicker && <div style={s.field}><span style={ui.label}>Facilities</span>{facilityPicker}</div>}
      {show.pipelines && pipelinePicker && <div style={s.field}><span style={ui.label}>Pipelines</span>{pipelinePicker}</div>}
      {(!summary || summary.formations?.length > 0 || formation) && <div style={s.field}><span style={ui.label}>Formation</span>
        <FormationPicker formations={summary?.formations} value={formation} onChange={setFormation} /></div>}
      {(!summary || summary.fields?.length > 0 || field) && <div style={s.field}><span style={ui.label}>Field</span>
        <FieldPicker fields={summary?.fields} value={field} onChange={setField} /></div>}
      {show.wells && <div style={s.field}><span style={ui.label}>Rate · 12-mo</span>
        <RateFilter rate={rateRange} onRate={setRateRange} top={top} onTop={setTop} perMonth={rate === "month"}
          onUnit={setRate} /></div>}
      {show.wells && <div style={s.field}><span style={ui.label}>Data</span>
        <DataFilter value={dataKinds} onChange={setDataKinds} province={mapProvince} /></div>}
      <div style={s.field}><span style={ui.label}>Search</span>
        <SearchBox target={target} province={mapProvince} preset={demoSearch} onChoose={onSearch} /></div>
      <div style={s.field}><span style={ui.label}>Select</span>
        <div style={s.tools} role="group" aria-label="Select">
          <button type="button" aria-pressed={!drawing} onClick={() => setDrawing(false)}
            style={styleIf(ui.chip, !drawing, ui.chipOn)}><Icon as={MousePointer2} />Click</button>
          <button type="button" aria-pressed={drawing} onClick={() => setDrawing(true)}
            style={styleIf(ui.chip, drawing, ui.chipOn)}><Icon as={Lasso} />Draw area</button>
          {(selecting || drawing) && <button type="button" onClick={clear} style={ui.chip}><Icon as={X} />Clear</button>}
        </div></div>
      <div style={s.field}><span style={ui.label}>Step through</span>
        <div style={s.tools} role="group" aria-label="Filters">
          <StepThrough total={stepTotal} at={stepAt} noun={stepNoun} busy={stepBusy} onStep={stepBy} />
        </div></div>
    </div>
  );
}

const s = {
  stack: { display: "flex", flexDirection: "column", gap: 12, padding: "12px 14px 16px" },
  resetRow: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap",
              paddingBottom: 10, borderBottom: `1px solid ${C.line}` },
  off: { opacity: 0.45, cursor: "default" },
  field: { display: "flex", flexDirection: "column", gap: 5, minWidth: 0 },
  tools: { display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" },
  select: { ...ui.input, width: "100%", padding: "6px 10px", cursor: "pointer" }
};
