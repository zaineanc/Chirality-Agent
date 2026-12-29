// The data sources Atlas downloads (menu 3), as described on the Source info page.
// Documents cited on the Data page and the Source info page
const LEARNING_AID = { label: "Petrinex learning aid", url: "https://www.petrinex.ca/media/4gfhoah5/pd_conventional_volumetrics_report.pdf" };
const AER_OIL = { label: "AER ST98 crude oil", url: "https://www.aer.ca/data-and-performance-reports/statistical-reports/alberta-energy-outlook-st98/crude-oil" };
const AER_BITUMEN = { label: "AER ST98 crude bitumen", url: "https://www.aer.ca/data-and-performance-reports/statistical-reports/alberta-energy-outlook-st98/crude-bitumen" };

export const SOURCES = [
  {
    name: "Petrinex public reference lists",
    short: "Reference lists",
    feeds: ["infrastructure", "water"],
    fresh: "Petrinex public reference",
    regions: ["Alberta"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/PD/Pages/default.aspx",
    summary: "AB registry lists: every registered company and reporting facility.",
    contains: [
      "BA Identifiers: every company's BA code, legal name, status (ACTIVE, AMALGAMATED, STRUCK...)",
      "Facility IDs: code, name, location, Lic., status, operator"
    ],
    usedFor: "Operator identity/status, operated fac. (type, location, status), water handling fac.",
    updates: "PDFs (~10,000 pages), regenerated daily",
    files: [
      { label: "BA Identifiers (PDF)", url: "https://www.petrinex.gov.ab.ca/bbreports/PRABAIdentifiers.pdf" },
      { label: "Facility IDs (PDF)", url: "https://www.petrinex.gov.ab.ca/bbreports/PRAFacilityIds.pdf" }
    ]
  },
  {
    name: "Petrinex volumetric data",
    short: "Volumes",
    feeds: ["production", "weighting", "water", "emissions", "areas"],
    fresh: "Petrinex volumetric",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/PD/Pages/default.aspx",
    summary: "Monthly AB and SK facility volumes: produced, injected, flared, vented, fuel.",
    contains: [
      "One file per province and month since Jan 2022 (AB ~8 MB zipped, SK ~3 MB)",
      "SK 5-digit operator codes are linked to the same-name AB company, so totals cover both provinces (split by province in reports and exports)",
      "Atlas totals each month by operator, activity and product, and by facility (type, location) for prod., Inj., flaring, venting, fuel; files not kept"
    ],
    usedFor: "Prod. (oil, gas, cond.), oil/gas weighting, produced and source water, water and steam Inj., flared, vented and fuel gas; monthly exports by fac. type and area",
    updates: "~1 month after the production month; each update re-downloads the last 12 months (operators amend)",
    notes: "Excludes oil sands mining and waste plants; withholds confidential and experimental volumes and some fac. types (see Production). Gross operated; raw facility gas. Flared/vented = emission indicators, not measurements.",
    files: [{ label: "Learning aid: conventional volumetrics (PDF)", url: LEARNING_AID.url }]
  },
  {
    name: "AER ST37 List of Wells in Alberta (licences)",
    short: "Well licences",
    feeds: ["wells"],
    fresh: "AER data",
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/statistical-reports/st37",
    summary: "Every AB well Lic., licensee and status.",
    contains: ["Lic. number, licensee (BA), Lic. status (Issued, Amended, Suspension, Abandoned, RecCertified...) and date"],
    usedFor: "Wells by Lic. status; new licences, last 12-mo",
    updates: "Excel in a zip (~200 MB), monthly; downloaded only when changed",
    notes: "Licences, not producing wells: some were never drilled or no longer produce. ST37's surface-hole sheet; replaced the Tableau licence list (kept timing out) on 2026-12-21.",
    files: [{ label: "ST37 (zip)", url: "https://static.aer.ca/prd/documents/sts/st37/ST_37_Excel.zip" }]
  },
  {
    name: "AER FIS Incident Release Report",
    short: "Releases",
    feeds: ["integrity"],
    fresh: "AER data",
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/field-surveillance-incident-inspection-list",
    summary: "Releases in AER's Field Inspection System.",
    contains: ["Date, source (pipeline, well, facility), cause, failure type, substance, volume, licensee at the time"],
    usedFor: "Integrity: releases by year, source, cause, failure type; largest recent release",
    updates: "CSV (~42 MB), monthly",
    notes: "Releases stay with the licensee at the time (bought assets bring no history). ~7,000 old releases without a licensee code left out.",
    files: []
  },
  {
    name: "AER Inactive Well Licence List (Directive 013)",
    short: "Inactive wells",
    feeds: ["wells", "integrity"],
    fresh: "AER data",
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/regulating-development/rules-and-directives/directives/directive-013",
    summary: "Inactive wells under Directive 013 (suspension requirements).",
    contains: ["Lic., licensee (BA), UWI, inactive date, compliance status, AER risk class"],
    usedFor: "Inactive wells per operator; non-compliant count",
    updates: "Excel (~12 MB), daily",
    files: [{ label: "Inactive Well Licence List (XLSX)", url: "https://static.aer.ca/prd/data/codes/Inactive_Well_Licence_List.xlsx" }]
  },
  {
    name: "AER hydraulic fracturing water and chemical use",
    short: "Frac water and proppant (AB)",
    feeds: ["technology", "water"],
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/hydraulic-fracture-fluid-data",
    summary: "What operators disclose for each frac: water, proppant, additives.",
    contains: ["Lic., UWI, stages, start / end dates, total water (m³), each component with its amount (proppant in t), ingredients"],
    usedFor: "Each well's frac water and proppant: well Details, the map table",
    updates: "Pipe-delimited CSV (~220 MB), monthly",
    notes: "As operators disclose them. Internal use with attribution; outside Chirality needs the AER's OK.",
    files: [{ label: "Summary chemical and water use (CSV)", url: "https://static.aer.ca/prd/documents/by-topic/hydraulic-fracturing/SummaryChemical-WaterUse.csv" }]
  },
  {
    name: "AER hydraulic fracturing water sources",
    short: "Frac water sources (AB)",
    feeds: ["technology", "water"],
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/hydraulic-fracture-fluid-data",
    summary: "Where each frac job's water came from.",
    contains: ["UWI, source type, location, supplier, zone, water well, facility, diversion licence, dates, rates, volume (m³), TDS"],
    usedFor: "Water page (sources, haul, operators, suppliers), Exports: Frac water sources, Linked wells",
    updates: "Pipe-delimited CSV (~14 MB), monthly",
    notes: "As filed. Licence taken from the frac disclosures by UWI. Internal use with attribution; outside Chirality needs the AER's OK.",
    files: [{ label: "Water source data (CSV)", url: "https://static.aer.ca/prd/documents/by-topic/hydraulic-fracturing/WaterSourceData.csv" }]
  },
  {
    name: "AER active disposal well list",
    short: "Disposal wells (AB)",
    feeds: ["water"],
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca",
    summary: "Every active disposal well: approval, holder, class.",
    contains: ["Approval no., holder, scheme status, type and sub type (Directive 051 class), field, production string UWI, dates"],
    usedFor: "Water page: Disposal wells by holder, distance from recent frac jobs",
    updates: "Spreadsheet, monthly",
    notes: "As filed; placed on the map through Petrinex well IDs and AER licences. Internal use with attribution; outside Chirality needs the AER's OK.",
    files: [{ label: "Active disposal well list (XLSX)", url: "https://www.aer.ca/prd/documents/data/ActiveDisposalWellList.xlsx" }]
  },
  {
    name: "BC oil and gas short-term water use permits",
    short: "Water permits (BC)",
    feeds: ["water"],
    regions: ["British Columbia"],
    provider: "BC Energy Regulator (BC Geographic Warehouse)",
    site: "https://catalogue.data.gov.bc.ca/dataset/671ea63e-debe-4903-b467-f24a4270ff6f",
    summary: "Who may take how much water, from where, when.",
    contains: ["Permit and point of diversion, source type and name, purpose, approved m³ per day and in total, dates, status, proponent, location"],
    usedFor: "Water page: Permits in force against the frac water used",
    updates: "Map service layer (OG_WATER_SOURCE_PERMIT_SP), checked every update",
    notes: "Access Only: internal use.",
    files: [{ label: "Map service layer", url: "https://delivery.maps.gov.bc.ca/arcgis/rest/services/whse/bcgw_pub_whse_mineral_tenure/MapServer/4" }]
  },
  {
    name: "National Road Network (NRN)",
    short: "Roads",
    feeds: ["water"],
    regions: ["Alberta", "British Columbia", "Saskatchewan"],
    provider: "Statistics Canada / Natural Resources Canada",
    site: "https://open.canada.ca/data/en/dataset/3d282116-e556-400c-9306-ca1a3cada77f",
    summary: "Every public road segment, as a graph of junctions.",
    contains: ["Road segments: geometry, class, paved or not"],
    usedFor: "Water page: road km from each frac well to its water sources and to the nearest known source; haul map",
    updates: "GeoPackage per province, annually; downloaded once a year",
    notes: "Lease roads mostly missing: a well joins at its nearest road in a straight line. Open Government Licence – Canada.",
    files: [{ label: "Alberta GeoPackage", url: "https://geo.statcan.gc.ca/nrn_rrn/ab/nrn_rrn_ab_GPKG.zip" }]
  },
  {
    name: "CanVec 1:250,000 hydro features",
    short: "Lakes and rivers",
    feeds: ["water"],
    regions: ["Alberta", "British Columbia", "Saskatchewan"],
    provider: "Natural Resources Canada",
    site: "https://open.canada.ca/data/en/dataset/8ba2aa2a-7bb9-4448-b4d7-f164409fe056",
    summary: "Permanent lakes and rivers.",
    contains: ["Water bodies (lakes 0.01 km² and up) and watercourses: geometry, permanence"],
    usedFor: "Water page: km from each frac well to the nearest lake and river; haul map",
    updates: "Shapefiles per province; downloaded once a year",
    notes: "No names in these files. Open Government Licence – Canada.",
    files: [{ label: "Alberta hydro shapefiles", url: "https://ftp.maps.canada.ca/pub/nrcan_rncan/vector/canvec/shp/Hydro/canvec_250K_AB_Hydro_shp.zip" }]
  },
  {
    name: "Alberta P&NG public offerings and results",
    short: "Land sales (AB)",
    feeds: ["acquisitions"],
    regions: ["Alberta"],
    provider: "Government of Alberta (Alberta Energy)",
    site: "https://content2.energy.alberta.ca/petroleum-and-natural-gas-tenure-public-offerings-and-results",
    summary: "Every Crown P&NG sale since 2024: what was offered, who bought it, for how much.",
    contains: ["Each parcel: lands (sections, quarters, LSDs), hectares, lease or licence, zone rights",
               "Results: status, bonus, $/ha, the bidder (often a land broker)",
               "The next sales' parcels as offered"],
    usedFor: "Home's Land sales layer: parcels by $/ha, a parcel's Details, the wells inside it",
    updates: "XML per sale, every two weeks",
    notes: "Outlines from the Alberta Township System (Open Government Licence – Alberta). Non-commercial use with credit.",
    files: []
  },
  {
    name: "Saskatchewan petroleum dispositions",
    short: "Land sales (SK)",
    feeds: ["acquisitions"],
    regions: ["Saskatchewan"],
    provider: "Government of Saskatchewan",
    site: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer/7",
    summary: "Current dispositions won at Crown sales, with their bonus bid.",
    contains: ["Each disposition: type, issue date, holder(s), hectares, bonus bid ($/ha), rights, outline"],
    usedFor: "Home's Land sales layer (Saskatchewan)",
    updates: "Map service, after each sale (about every two months)",
    notes: "Only dispositions still in force; holders today, not always the sale's bidder. Standard Unrestricted Use Data Licence v2.0.",
    files: []
  },
  {
    name: "BC Crown P&NG sale notices and results",
    short: "Land sales (BC)",
    feeds: ["acquisitions"],
    regions: ["British Columbia"],
    provider: "Government of British Columbia (Ministry of Energy and Climate Solutions)",
    site: "https://www2.gov.bc.ca/gov/content/industry/natural-gas-oil/petroleum-natural-gas-tenure/sales-results-statistics",
    summary: "Every Crown P&NG sale since Dec 2024: parcels sold, bonus, $/ha, buyers.",
    contains: ["Sold parcels (Disposed shapefile): title, lease or drilling licence, hectares, bonus, $/ha, buyers, rights",
               "This year's notices (Offered shapefile): every parcel offered, so unsold ones show as No bid"],
    usedFor: "Home's Land sales layer (BC)",
    updates: "Shapefiles and reports per sale, about every two months",
    notes: "Internal use, credited; outside Chirality needs the Province's permission. Earlier years' unsold parcels aren't drawn.",
    files: []
  },
  {
    name: "Alberta Crown P&NG agreements",
    short: "Rights (AB)",
    feeds: ["acquisitions"],
    regions: ["Alberta"],
    provider: "Government of Alberta (Alberta Energy and Minerals)",
    site: "https://geospatial.alberta.ca/titan/rest/services/energy/mineral_agreement/MapServer/8",
    summary: "Every active Crown P&NG lease and licence: who holds it, which zones, when it expires.",
    contains: ["Each agreement tract: number, lease or licence, term, holders and shares, zones, area, term date, expiry, outline"],
    usedFor: "Home's Rights layer (Alberta), a right's Details",
    updates: "Map service, every two months",
    notes: "Crown rights only; freehold is in no open file. Land posted for sale is in Land sales. Open Government Licence – Alberta.",
    files: []
  },
  {
    name: "Saskatchewan petroleum dispositions (all)",
    short: "Rights (SK)",
    feeds: ["acquisitions"],
    regions: ["Saskatchewan"],
    provider: "Government of Saskatchewan",
    site: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer/7",
    summary: "Every Crown disposition in force, not only those from recent sales.",
    contains: ["Each disposition: type, status, issue date, holders and shares, strata rights, hectares, outline"],
    usedFor: "Home's Rights layer (Saskatchewan)",
    updates: "Map service, after each sale",
    notes: "No expiry dates. Standard Unrestricted Use Data Licence v2.0.",
    files: []
  },
  {
    name: "BC Oil and Gas Tenure Registry Extract",
    short: "Rights (BC)",
    feeds: ["acquisitions"],
    regions: ["British Columbia"],
    provider: "Government of British Columbia (Ministry of Energy and Climate Solutions)",
    site: "https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad",
    summary: "Every active P&NG title: holders and shares, zones, first-term expiry.",
    contains: ["Titles, holders and shares, tract locations (NTS units, DLS sections), tract rights"],
    usedFor: "Home's Rights layer (BC), a title's Details",
    updates: "Zip of pipe-separated files (~40 MB), monthly",
    notes: "The Province's title outlines aren't open, so Atlas draws each title from its NTS units and DLS quarter sections; a fractional cell is drawn whole. Open Government Licence – BC.",
    files: [{ label: "Registry extract (zip)", url: "https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad/resource/c212a8a7-c625-4464-b9c8-4527c843f52f/download/ips_extract.zip" }]
  },
  {
    name: "Petrinex Business Associates",
    short: "Business associates",
    feeds: ["acquisitions"],
    fresh: "Petrinex Business Associates",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/public-data/apd/",
    summary: "Every Petrinex company: corporate status and, if amalgamated, the company it merged into.",
    contains: [
      "~19,000 AB and 26,000 SK companies: legal name, corporate status",
      "Amalgamations: 3,209 AB, 1,018 SK, with code merged into and date"
    ],
    usedFor: "Company groups: SK amalgamations put the merged company in its buyer's group (its fac. moves = mergers); AB's stored, not applied",
    updates: "Rebuilt nightly; both provinces (~0.8 MB each) each update, kept if changed",
    notes: "Hand-confirmed links (reference/company_review.csv) win over amalgamation records.",
    files: []
  },
  {
    name: "Petrinex Facility Operator History",
    short: "Operator history",
    feeds: ["acquisitions"],
    fresh: "Petrinex Facility Operator History",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/public-data/apd/",
    summary: "Every AB and SK facility's operators, month by month.",
    contains: [
      "Each facility's operators and takeover month (459,000 periods: 376,000 AB, 84,000 SK)",
      "Changes grouped by month: many fac. moving between two operators at once = a deal"
    ],
    usedFor: "Transfers: fac. bought/sold, mergers (seller amalgamated into buyer), asset transfers, dates, counterparties",
    updates: "Rebuilt nightly; both provinces (~7 MB, ~1.4 MB) each update, kept if changed",
    notes: "Fac. counts include inactive fac.: deal size, not prod. Moves within a confirmed group left out. SK amalgamation records not used yet: an SK merger shows as an asset transfer unless confirmed in our company links.",
    files: []
  },
  {
    name: "Petrinex Well Infrastructure",
    short: "Well infrastructure",
    feeds: ["wells", "areas"],
    fresh: "Petrinex Well Infrastructure",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/public-data/apd/",
    summary: "Every AB and SK well: status, licensee, field (AB), pool.",
    contains: [
      "One row per well event (completed zone; ~824,000: 666,000 AB, 158,000 SK): status, fluid, licensee, reporting fac., field, pool, spud date, direction",
      "Wells counted by current licensee"
    ],
    usedFor: "Wells by status, producing areas (fields), formations (single-zone wells), drilling",
    updates: "Rebuilt nightly; both provinces (~67 MB, ~13 MB) each update, kept if changed",
    notes: "Most producing wells are commingled: no formation. Confidential wells hide their pool. SK has no field names: areas are pools.",
    files: []
  },
  {
    name: "ECCC Greenhouse Gas Reporting Program (GHGRP)",
    short: "GHGRP",
    feeds: ["emissions"],
    fresh: "ECCC Greenhouse Gas",
    regions: ["Alberta", "Saskatchewan", "British Columbia"],
    provider: "Environment and Climate Change Canada",
    site: "https://open.canada.ca/data/en/dataset/a8ba14b7-7f23-462a-bdbb-83b0ef629823",
    summary: "Yearly GHG emissions of facilities over the reporting threshold.",
    contains: [
      "Per facility and year since 2004: CO2, methane, other gases (t CO2e), reporter, Business Number, location, industry",
      "From 2022 by source: combustion, flaring, venting, fugitive, process..."
    ],
    usedFor: "Reported emissions (totals, methane, main sources, largest fac.) for AB, SK, BC fac. reported by our operators",
    updates: "Two CSVs (~21 MB), yearly, ~19 months after the year; re-downloaded only when changed",
    notes: "Threshold only: totals understate the footprint. Linked to Petrinex operators by exact name: subsidiaries and partnerships under own names may be missing.",
    files: []
  },
  {
    name: "Federal grants and contributions",
    short: "Federal grants",
    feeds: ["technology", "emissions"],
    fresh: "Federal grants",
    regions: ["Canada-wide"],
    provider: "Government of Canada",
    site: "https://open.canada.ca/data/en/dataset/432527ab-7aac-45b5-81d6-7597107a7013",
    summary: "Every federal grant and contribution agreement.",
    contains: [
      "Recipient, department, program, project, value, dates, amendments",
      "Queried by our operators' names only (of 1.3 million); latest amended total kept"
    ],
    usedFor: "Federally funded tech and emissions projects (e.g. Emissions Reduction Fund, Energy Innovation Program, Clean Fuels, Strategic Innovation Fund)",
    updates: "Quarterly; one query per update",
    notes: "Employment programs (e.g. Canada Summer Jobs) left out. Committed totals, not amounts paid.",
    files: [{ label: "Search grants and contributions", url: "https://search.open.canada.ca/grants/" }]
  },
  {
    name: "BC Energy Regulator data",
    short: "BC wells and volumes",
    feeds: ["production", "wells", "areas", "weighting", "infrastructure", "water", "acquisitions", "technology", "emissions",
            "integrity"],
    fresh: "BC volumes",
    regions: ["British Columbia"],
    provider: "BC Energy Regulator",
    site: "https://www.bcogc.ca/data-centre/",
    summary: "BC monthly prod., flaring, Inj., completions, wells and fac. with locations, pipeline incidents, dormant wells.",
    contains: [
      "Prod. by well and month since Jan 2022 (oil, cond., gas, water; no operator), wells with status and operator, drilling events, fac. operator history",
      "BC codes (BC + 5 digits) linked to the same-name AB company, so totals cover every province (split in reports and exports)",
      "Volumes credited to each well's current operator (no per-well history published): a recently bought well shows its whole history under the buyer",
      "Flared/vented gas from fac. receipts (mostly gas plants, compressors), credited to that month's fac. operator",
      "Water and gas Inj./disposal per well with scheme type (e.g. waterflood); prod. by formation; completions and workovers (fracs) since 2022",
      "Fac. list (all statuses; cancelled permits left out) and fac. prod. from receipts, credited to that month's fac. operator",
      "Locations: surveyed well coordinates; a fac. takes a same-site well's, else its NTS unit centre or section wells (approx.)",
      "Pipeline incidents (pipelines only) and dormant wells (BC rule, not AB inactive); operator names linked to codes by exact name",
      "Permitted pipeline routes (6,145 segments, ~21,500 km) recorded since Jul 2016, incl. some older pipelines; not all. Contains information licensed under the Open Government Licence – British Columbia"
    ],
    usedFor: "BC prod., oil/gas weighting, water Inj./disposal, flaring/venting, wells by status, areas, formations, drilling, fracs, fac., pipeline incidents, dormant wells, fac. moves, the map",
    updates: "Prod. monthly, well and fac. files ~weekly; changed files downloaded",
    notes: "Internal use only: no reproduction or redistribution without the Province of BC's permission. Well/fac. spills not published by operator (pipeline incidents only). Fuel gas not loaded (some fac. report all throughput as fuel). Horizontals recognised by name (HZ). Fac. prod. from receipts (~99% of well gas).",
    files: [
      { label: "Production (prod_csv.zip)", url: "https://iris.bcogc.ca/download/prod_csv.zip" },
      { label: "Wells and drilling (drill_csv.zip)", url: "https://iris.bcogc.ca/download/drill_csv.zip" },
      { label: "Facility index (facindex.csv)", url: "https://iris.bcogc.ca/download/facindex.csv" },
      { label: "Incidents in BC (map service)", url: "https://geoweb-ags.bc-er.ca/arcgis/rest/services/OPERATIONAL/INCIDENT_LOCATION_PT/FeatureServer/0" },
      { label: "Dormant well population (CSV)", url: "https://reports.bc-er.ca/ogc/f?p=200:81::CSV" },
      { label: "Pipeline segments (map service)", url: "https://geoweb-ags.bc-er.ca/arcgis/rest/services/PASR/PASR_PL_SEGMENT_LN/FeatureServer/0" },
      { label: "Open Government Licence – British Columbia", url: "https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc" }
    ]
  },
  {
    name: "BCER hydraulic fracturing disclosures (FracFocus)",
    short: "Frac water and proppant (BC)",
    feeds: ["technology", "water"],
    regions: ["British Columbia"],
    provider: "BC Energy Regulator",
    site: "https://www.bc-er.ca/data-reports/data-centre/",
    summary: "What operators disclose to FracFocus for each BC frac.",
    contains: ["WA number, frac date, total water (m³), each ingredient's share of the fluid's mass"],
    usedFor: "Each well's frac water, and proppant estimated from its mass share: well Details, the map table",
    updates: "CSV (~40 MB, the whole history); new disclosures within 30 days of a completion",
    notes: "Proppant is published as a share of mass only: tonnes = water m³ × proppant % ÷ (total % − proppant %), an estimate. Internal use only, credited.",
    files: [{ label: "Complete FracFocus data (CSV)", url: "https://reports.bc-er.ca/ogc/f?p=200:2::CSV" }]
  },
  {
    name: "BCER well tests, completion detail and analyses",
    short: "Well detail (BC)",
    feeds: ["technology"],
    regions: ["British Columbia"],
    provider: "BC Energy Regulator",
    site: "https://www.bc-er.ca/data-reports/data-centre/",
    summary: "Each well's completion and workover events, frac treatments, tests and analyses, as filed.",
    contains: ["Frac treatment per stage (fluid, acid, pressures, rate, proppant), perforations, completion and workover events, status history, AOF tests, pressure surveys, DSTs, pay zones, cores, abandonment plugs, water / gas / oil analyses, logs run"],
    usedFor: "Exports: Completions and Linked groups",
    updates: "drill_csv.zip (weekly) and hydraulic_fracture_csv.zip (IRIS, ~14 MB)",
    notes: "As filed, keyed by WA number. Internal use only, credited.",
    files: [{ label: "Drilling data (ZIP)", url: "https://iris.bcogc.ca/download/drill_csv.zip" },
            { label: "Hydraulic fracture data (ZIP)", url: "https://iris.bcogc.ca/download/hydraulic_fracture_csv.zip" }]
  },
  {
    name: "Alberta Township System (ATS v4.1)",
    short: "Alberta township grid",
    feeds: [],
    regions: ["Alberta"],
    provider: "Government of Alberta",
    site: "https://geospatial.alberta.ca/titan/rest/services/base/alberta_township_system/MapServer",
    summary: "AB survey grid: townships, sections, quarters, LSDs (map Grid layer).",
    contains: [
      "Township outlines, range and meridian (7,237), fetched once",
      "Sections, quarters, LSDs with labels, from the province's map service when zoomed in"
    ],
    usedFor: "Map Grid layer, AB",
    updates: "Rarely changes; fetched when the layer is first turned on",
    notes: "Open Government Licence – Alberta. Wins over the DLS grid where both exist.",
    files: [
      { label: "Open Government Licence – Alberta", url: "https://open.alberta.ca/licence" }
    ]
  },
  {
    name: "Dominion Land Survey grid",
    short: "DLS township grid",
    feeds: [],
    regions: ["Saskatchewan", "British Columbia"],
    provider: "Indigenous Services Canada",
    site: "https://geo.sac-isc.gc.ca/geomatics/rest/services/ATRIS_PRD/DOMINION_LAND_SURVEY_E/MapServer",
    summary: "Federal DLS townships across MB, SK, AB and BC's Peace River Block (map Grid layer outside AB).",
    contains: [
      "Township outlines, range and meridian, E1 to W6 (22,137), fetched once"
    ],
    usedFor: "Map Grid layer outside AB",
    updates: "Rarely changes; fetched when the layer is first turned on",
    notes: "ISC ATRIS map service; no licence stated. Townships only.",
    files: []
  },
  {
    name: "AER spatial files",
    short: "AB well, facility and pipeline locations",
    feeds: ["infrastructure", "integrity"],
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/statistical-reports/st37",
    summary: "AB well, fac., release and pipeline locations for the map.",
    contains: [
      "ST37: surface lat/long per well Lic. (540,000)",
      "ST102: a point per fac., by Petrinex ID (125,000, all statuses)",
      "FIS releases: a point each, joined to AER's release table by incident number",
      "Enhanced Pipeline: licensed segment routes (323,000) with licensee code, substance, status, diameter, material; no low-pressure distribution lines"
    ],
    usedFor: "AB map: wells, fac., releases, inactive wells, op. changes, pipelines, details, area totals",
    updates: "ST37, ST102, pipelines monthly; changed files downloaded",
    notes: "AER data, internal use, AER credited. Reselling or redistributing whole files needs AER's written permission.",
    files: [
      { label: "ST37 wells (Excel)", url: "https://static.aer.ca/prd/documents/sts/st37/ST_37_Excel.zip" },
      { label: "ST102 facilities (shapefile)", url: "https://static.aer.ca/prd/data/codes/ST102-SHP.zip" },
      { label: "Releases (shapefile)", url: "https://static.aer.ca/prd/documents/data/FIS_EDD_SHP.zip" },
      { label: "Pipelines (shapefile)", url: "https://static.aer.ca/prd/data/pipeline/Pipelines_SHP.zip" },
      { label: "AER copyright and disclaimer", url: "https://www.aer.ca/copyright-and-disclaimer" }
    ]
  },
  {
    name: "Saskatchewan petroleum and pipeline maps",
    short: "SK well, incident and pipeline locations",
    feeds: ["infrastructure", "integrity"],
    regions: ["Saskatchewan"],
    provider: "Government of Saskatchewan",
    site: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer",
    summary: "SK well, incident and pipeline locations (Ministry of Energy and Resources map services).",
    contains: [
      "Surface lat/long, formation and pool per completion (matched to Petrinex SK well IDs)",
      "Incidents since 1961: point, land location, reporter code (volumes without unit)",
      "Pipelines and flowlines (~100,000 segments): owner code, substance, status",
      "SK fac. have no published coordinates: placed at their section's wells"
    ],
    usedFor: "SK map: wells, fac., incidents, op. changes, pipelines, details, area totals",
    updates: "~Daily; re-downloaded each update, kept if changed",
    notes: "Contains information licensed under the Government of Saskatchewan Standard Unrestricted Use Data Licence (Version 2.0). Pipeline service states no licence: assumed the same, not yet confirmed.",
    files: [
      { label: "Petroleum map service", url: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer" },
      { label: "Pipelines map service", url: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Pipelines/MapServer" },
      { label: "Standard Unrestricted Use Data Licence v2.0", url: "https://gisappl.saskatchewan.ca/Html5Ext/Resources/GOS_Standard_Unrestricted_Use_Data_Licence_v2.0.pdf" }
    ]
  }
];

// The brief's variables (CLAUDE.md "The brief it is working toward") and how far the data covers each, for the
// Data sources page's coverage matrix. A source's `feeds` lists the variables it supplies. status: covered | partial |
// limited. Keep in step with CLAUDE.md's "Not in the data" line.
export const BRIEF = [
  { key: "production", label: "Production", status: "covered", note: "Monthly oil, cond., gas, water; AB, SK, BC from 2022 (no oil sands mining)" },
  { key: "wells", label: "Well count", status: "covered", note: "Wells by status, licences, inactive wells" },
  { key: "areas", label: "Producing areas and formations", status: "partial", note: "Areas by Petrinex field/pool (BCER area in BC); AB formations for single-zone wells only (most commingled); BC prod. by formation" },
  { key: "weighting", label: "Oil vs. gas weighting", status: "covered", note: "Liquids share of boe" },
  { key: "infrastructure", label: "Operated infrastructure", status: "partial", note: "Fac. by type and status; BC pipeline routes (since 2016) on the map; AB and SK pipelines not yet" },
  { key: "water", label: "Produced-water indicators", status: "covered", note: "Water produced, injected (BC: and disposed), source water; water handling fac." },
  { key: "acquisitions", label: "Acquisition activity", status: "partial", note: "Fac. bought/sold, mergers, amalgamations; no deal terms" },
  { key: "technology", label: "Technology initiatives", status: "partial", note: "Federally funded projects, thermal AER decks, BC fracs and Inj. schemes" },
  { key: "emissions", label: "Emissions initiatives", status: "partial", note: "Reported GHG, flaring/venting (BC: fac. receipts, no fuel gas), federally funded projects; unfunded not yet" },
  { key: "integrity", label: "Integrity events", status: "covered", note: "AER releases, inactive wells (AB); BC pipeline incidents, dormant wells (map; BC well/fac. spills not published by operator)" },
  { key: "priorities", label: "Operational priorities", status: "limited", note: "Only thermal AER decks state plans; company documents would fill it" }
];

// What the production numbers (Data page, reports, exports) cover and how to read them. Every statement names where
// it comes from: a published document (link) or how Atlas calculates (no link). No company names: the target list is
// confidential. Checked figures carry the date they were checked.
export const PRODUCTION_COVERAGE = {
  summary: [
    "Group's operated fac. volumes: Petrinex (AB, SK), BCER (BC)",
    "Excludes oil sands mining, gas plant NGLs, other provinces/countries",
    "Raw facility gas: doesn't match company-reported gas"
  ],
  included: [
    { text: "Oil, cond., gas and water reported as produced by the group's operated fac. Petrinex OIL = \"Crude Oil, Crude Bitumen\": in-situ bitumen counts as oil.",
      sources: [LEARNING_AID] },
    { text: "AB and SK, Jan 2022 to Petrinex's latest month; BC from BCER, credited to each well's current operator.", sources: [] },
    { text: "Checked 2026-10-05: Atlas AB oil 2025 = 2,484.7 Mbbl/d; AER 547.7 crude + 1,950.0 in-situ bitumen = 2,497.7 (0.5% apart).",
      sources: [AER_OIL, AER_BITUMEN] }
  ],
  excluded: [
    { text: "Oil sands mining. Petrinex: \"excludes Waste Plant and Oil Sands volumetric reporting\". In-situ stays; mined bitumen doesn't (AER: 1,768.1 Mbbl/d, AB 2025). Miners show only other prod.",
      sources: [LEARNING_AID, AER_BITUMEN] },
    { text: "Gas plant NGLs (ethane, propane, butane...): liquids = oil + cond. only, so a company's \"crude oil and NGLs\" is higher.",
      sources: [] },
    { text: "Withheld: confidential and experimental volumes; terminals, meter stations, pipelines, custom treating, refineries, gas plant fractionation.",
      sources: [LEARNING_AID] },
    { text: "Prod. outside AB, SK, BC (other provinces, offshore, international).", sources: [] }
  ],
  reading: [
    { text: "Gross operated: 100% of operated fac. volumes, not the company's share (companies report WI before royalties), so they differ where partners own part.",
      sources: [] },
    { text: "Raw facility gas. Checked 2026-10-05 vs two companies' Q2 2026 reports: no match (one lower, one higher), reason unknown. Don't quote as a company's gas prod.",
      sources: [] },
    { text: "Units as reported: liquids m³, gas 10³m³. bbl = m³ × 6.2898; gas boe = 10³m³ × 35.3147 ÷ 6.",
      sources: [LEARNING_AID] },
    { text: "Operators amend recent months; the last 12 are re-downloaded each update, so they can change.", sources: [] }
  ]
};

// What no current source covers, and where it could come from (the agreed roadmap)
export const NOT_COVERED = [
  { variable: "Oil sands mining volumes", from: "Not in Petrinex public file; AER statistical reports or company quarterlies" },
  { variable: "Gas plant NGLs", from: "Petrinex NGL and Marketable Gas Volumes (not checked yet) or company reports" },
  { variable: "Unfunded tech and emissions initiatives", from: "Emissions Reduction Alberta, Alberta Emission Offset Registry, company documents (thermal: AER in-situ decks)" },
  { variable: "Commingled well formations", from: "AER zone data (e.g. ST37)" },
  { variable: "SK fac. list and integrity records", from: "Petrinex SK infrastructure files, SK Ministry of Energy and Resources" },
  { variable: "BC well/fac. spills", from: "BCER incident records (not published by operator)" },
  { variable: "BC fuel gas", from: "BCER fac. receipts, once lease fuel is checked per fac." },
  { variable: "Ops outside AB, SK, BC", from: "MB and US regulators (not in scope)" },
  { variable: "Deal terms (price, reasons)", from: "Company press releases (fac. moved are in the data)" },
  { variable: "Operational priorities", from: "Annual and sustainability reports, investor decks, operators' careers pages (thermal: AER in-situ decks)" }
];
