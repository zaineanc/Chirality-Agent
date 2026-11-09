# Environmental map layers for Atlas: open data research (2026-11-06)

Read-only research for the data-sharing / benchmarking direction. Licences were quoted from each page or service the
research read; "not stated" means the page gave none. Nothing was loaded into Atlas. Licence short names:
OGL-Canada = "Open Government Licence - Canada"; OGL-AB / OGL-BC = the Alberta / British Columbia versions;
SK = "Government of Saskatchewan Standard Unrestricted Use Data Licence (Version 2.0)" (commercial use allowed, with
attribution). "Access Only" (BC) = "reproduction is not permitted without written permission".

## All three provinces (federal)
| Layer | Publisher | Where | Licence | Notes |
|---|---|---|---|---|
| National Earthquake Database | NRCan | earthquakescanada.nrcan.gc.ca/fdsnws/event/1/query (FDSN, text) | "Earthquakes Canada Usage Guidelines" (not read); cite DOI 10.17616/R3TD24 | Labels suspected industry-related events |
| MRDEM elevation 30 m | NRCan | open.canada.ca 18752265-bda3-498c-a4ba-9dfe68cb98da (VRT on S3, STAC, WMS) | OGL-Canada | Replaces CDEM; built for streaming |
| HRDEM lidar 1–2 m | NRCan | open.canada.ca 957782bf-847c-4644-a757-e383c0057995; mosaic 0fe65119-… | OGL-Canada | Partial coverage |
| 2020 Land Cover 30 m | NRCan | open.canada.ca ee1580ab-a23d-4f86-a09b-79763677eb47 | OGL-Canada | |
| National Hydro Network | NRCan | open.canada.ca a4b190fe-e090-4e6d-881e-b87956c07977 | OGL-Canada | |
| Aboriginal Lands of Canada | NRCan | open.canada.ca 522b07b9-78e2-4819-b736-ad9208eb1067 | OGL-Canada | Monthly |
| Historic treaties | CIRNAC / ISC | open.canada.ca f281b150-0645-48e4-9c30-01f55f93f78e | OGL-Canada | Boundaries estimated |
| CPCAD protected areas | ECCC | open.canada.ca 6c343726-1e92-451a-876a-76e17d398a1c | OGL-Canada | Annual (Dec 2025) |
| Critical habitat, species at risk | ECCC | open.canada.ca 47caa405-be2b-4e9e-8f53-c478ade2ca74 | OGL-Canada | Guidance only; caribou not confirmed; ECCC map server blocks scripts |
| National Burned Area Composite / Fire Database / hotspots | NRCan CFS | cwfis.cfs.nrcan.gc.ca/downloads/ | Not confirmed | 1972–2025; ~1 GB zips |
| NPRI facilities | ECCC | open.canada.ca 3b7dd693-52dc-4e55-828f-37c8172f009b | OGL-Canada | Coordinates not confirmed |
| National Wetlands Inventory | ECCC | canada.ca …/canadian-national-wetland-inventory | Not found on page | BC + SK, not Alberta |

## Alberta
| Layer | Publisher | Where | Licence | Notes |
|---|---|---|---|---|
| Alberta Earthquakes | AER / AGS | services2.arcgis.com/jQV6VMr2Loovu7GU/…/Alberta_Earthquakes_view/FeatureServer/0 | OGL-AB + credit AER/AGS | 15,758 events 2006 → now |
| AER Order System (Subsurface Orders + Pool_region) | AER | static.aer.ca/prd/data/shapefiles/AER_Order_System_SHP.zip (65 MB, monthly) | AER non-commercial; commercial needs permission | 9 subsurface-order areas (SO1B Montney-Lower Doig, SO2 Duvernay…); 67,408 pool polygons, every formation |
| Water licences | EPA | open.alberta.ca/dataset/water-licence-data (CSV) | OGL-AB | Monthly |
| Groundwater wells | EPA | geospatial.alberta.ca/titan/…/groundwater_layers/MapServer/0 | **Redistribution needs written authorisation** | 453,126 wells |
| AER water use 2024 | AER | static.aer.ca/prd/documents/reports/2024WaterUseData.xlsx | AER terms | Annual |
| Wildlife sensitivity (caribou ranges, grizzly zones…) | EPA | geospatial.alberta.ca/titan/…/wildlife_sensitivity_mammals_10tm_nad83_aep/MapServer | "Copyright Government of Alberta", no licence | Confirm before use |
| Caribou sub-regional plans; grizzly recovery zones; ACIMS sensitive occurrences | EPA | open.alberta.ca gda-e743f418-…, gda-9b7d92cb-…; mimas FeatureServer | OGL-AB | |
| Parks and protected areas | EPA | titan/…/parks_protected_areas_alberta/FeatureServer | OGL-AB | |
| Land-use regions; Green/White area | GoA | titan/…/goa_administrative_area, asrd_administrative_area | OGL-AB | |
| Indian reserves; Métis settlements; treaty boundary | GoA | titan/…/federal_indian_reserve, municipal_metis_settlement_public, federal_treaty_public | OGL-AB | |
| Merged Wetland Inventory; Wet Areas Mapping | EPA | titan/…/alberta_merged_wetland_inventory | **All rights reserved; signed licence agreement** | |
| Provincial DEM 25 m | GoA | open.alberta.ca gda-c16469a2-… (via Altalis) | OGL-AB | |
| Geological Framework v3 / v2 picks and grids | AGS | ags.aer.ca/node/19902, /node/19670 | OGL-AB + credit | Formation tops/structure |
| Wildfire perimeters 1931–2025 | GoA | alberta.ca/system/files/fp-historical-wildfire-perimeter-data.zip | Not stated | Points 2006–2025 CSV: OGL-AB |
| ABMI Human Footprint 2023 | ABMI | ftp-public.abmi.ca/GISData/HumanFootprint/2023/ (4.5 GB) | Free to supply, credit ABMI | |
| Sour gas / H2S zones | — | not found | | |

## British Columbia
| Layer | Publisher | Where | Licence | Notes |
|---|---|---|---|---|
| Induced seismic events ML ≥ 1.5 | BCER | bc-er.ca/files/operations-documentation/Induced-Seismicity-Data-and-Submission/main_origin_mag_1point5ml_up.csv; geoweb-ags.bc-er.ca GEOLOGY/SEISMIC_EVENT_PT, SEISMIC_AREA_PY | BCER site terms (no reproduction without permission) | 8,696 events 2014 → 2026-11-05; 2 monitoring areas |
| Oil & gas short-term water use permits | BCER | WHSE_MINERAL_TENURE.OG_WATER_SOURCE_PERMIT_SP | **Access Only** | 6,084, daily |
| Water rights licences | BC | WHSE_WATER_MANAGEMENT.WLS_WATER_RIGHTS_LICENCES_SV | **Access Only** | 118,299 |
| Groundwater wells (GWELLS); aquifers | BC | GW_WATER_WELLS_WRBC_SVW; GW_AQUIFERS_CLASSIFICATION_SVW | OGL-BC | API has owner names: leave out |
| Caribou herds; ungulate winter range; wildlife habitat areas | BC | GCPB_CARIBOU_POPULATION_SP; WCP_UNGULATE_WINTER_RANGE_SP; WCP_WILDLIFE_HABITAT_AREA_POLY | OGL-BC | |
| Boreal caribou plan zones | BCER | geoweb …/PROJECT/CARIBOU_MGMT_ZONES_PY | Not stated | |
| Parks / protected areas; conservancies; legal OGMAs | BC | TA_PARK_ECORES_PA_SVW; TA_CONSERVANCY_AREAS_SVW; RMP_OGMA_LEGAL_CURRENT_SVW | OGL-BC | |
| Indian reserves | GeoBC | CLAB_INDIAN_RESERVES | OGL-Canada | |
| Modern treaty areas | BC | FNT_TREATY_AREA_SP | **Access Only** | |
| Blueberry River FN agreement layers | BCER | geoweb …/PROJECT/BRFN_Agreement and siblings | Not stated | |
| Agricultural Land Reserve | ALC | OATS_ALR_POLYS | OGL-BC | Quarterly |
| Wetlands (Freshwater Atlas) | GeoBC | FWA_WETLANDS_POLY | OGL-BC | 375,178 polygons |
| DEM (CDED 1:250k); LiDAR | BC | pub.data.gov.bc.ca/datasets/175624/; catalogue "lidar" | OGL-BC | |
| BCER pool contours, play trends | BCER | WHSE_MINERAL_TENURE OG layers | **Access Only** | |
| Fire perimeters historical / current | BCWS | PROT_HISTORICAL_FIRE_POLYS_SP; PROT_CURRENT_FIRE_POLYS_SP | OGL-BC | |
| Air quality (hourly, verified) | BC | ftp.env.gov.bc.ca/pub/outgoing/AIR/AnnualSummary/ | OGL-BC | |
| Sour gas / H2S zones | — | not found (only a PDF of H2S by field) | | |
BCER well files Atlas already downloads also hold ground and KB elevation, bottom-hole locations, formation tops
(`form_top.csv`, 236,274 rows; Montney tops for 5,809 wells) and pay zones (`pay_zone.csv`).

## Saskatchewan
| Layer | Publisher | Where | Licence | Notes |
|---|---|---|---|---|
| Water wells (public) | Water Security Agency | gis.wsask.ca/arcgiswa/rest/services/Public/Water_Wells/MapServer/4 | SK | ~125,000, quarter-section centres |
| Sensitive surface/groundwater areas | Energy and Resources | gis.saskatchewan.ca/…/Economy/GroundWater/MapServer/0 | SK | SE Saskatchewan |
| Protected and conserved areas, representative areas, ecological reserves | Environment | gis.saskatchewan.ca/…/Planning/MapServer | Not stated on layers | |
| Woodland caribou range and habitat areas | SK | …/Habitat/MapServer/1; …/Wildlife/WoodlandCaribou/FeatureServer | Not stated | |
| Rare species (generalised); wetlands / string bog | SK | …/RareSpeciesGeneral; …/WaterSaturatedSoils | Not stated | |
| Orphan wells / facilities, incidents, potash restricted drilling | Energy and Resources | …/Economy/Petroleum layers 18, 19, 21, 9 | SK | |
| Water allocations; sour gas zones | — | not found | | |

## Red flags
- BC "Access Only": oil & gas water permits, water rights, modern treaty areas, BCER pool/play geology, fire restrictions.
- Alberta: Merged Wetland Inventory and Wet Areas Mapping need a signed licence; groundwater wells need written
  authorisation to redistribute; wildlife sensitivity, caribou zips and wildfire perimeters state no licence.
- AER and BCER data (incl. seismic events, subsurface orders) are internal / non-commercial; showing them to people
  outside Chirality needs permission.
- Not confirmed: fire data licences (federal), Earthquakes Canada usage guidelines, SK layers without a stated licence.
- No sour gas / H2S emergency-planning-zone data found in any province.
