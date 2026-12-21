# Yupana: product spec

One line: "Your SAP data already knows which builds are at risk, where the money is, and which records are wrong. Yupana counts it, proves every number, and hands you the tracker."

Name: a yupana was the Inca counting board. With the quipu, it was how the Inca Empire tracked and distributed goods and labor. Yupana is that counting tool, rebuilt for the ERP.

User: a supply chain data analyst on a business applications team at a manufacturer, plus the buyers and planners they support. Job to be done: answer questions across procurement, logistics, production and quality from SAP data, trust the data first, and hand stakeholders reliable trackers in Google Sheets, without days of manual ERP pulls.

Pitch order: (1) check the data, (2) find what will break, (3) trace why across logistics, quality and procurement, (4) act: a tracker in Sheets and a supplier brief.

Hackathon: ForgeHacks December 2026, Open Innovation track. Judged equally on impact, technical depth and AI use ("beyond a wrapper"), innovation, execution, presentation. Submission needs a public demo video (3 min or less), public GitHub repo with README, written description.

---

## 1. Data model (synthetic, SAP style)

Company: Northline Motors, a fictional electric vehicle maker ramping production. Two years of history ending today. Currency USD. One plant (WERKS = NL01).

Write each table as Parquet in data/raw/ and register DuckDB views over them in engine/db.py.

| Table | Meaning | Fields |
|---|---|---|
| LFA1 | Vendors (~60, including one planted duplicate, story 8) | LIFNR, NAME1, LAND1, ORT01, preferred_flag |
| T024 | Buyers / purchasing groups (8) | EKGRP, EKNAM |
| MARA | Materials (~400, 14 categories) | MATNR, MAKTX, MATKL, MEINS |
| T023T | Material group names | MATKL, WGBEZ |
| EKKO | Purchasing doc header | EBELN, BSTYP (F = PO, K = contract), LIFNR, EKGRP, BEDAT, WAERS, KDATB, KDATE (contracts only) |
| EKPO | Purchasing doc items | EBELN, EBELP, MATNR, MATKL, MENGE, NETPR, PEINH (always 1; the planted price errors in story 8 are priced per 100 but still say 1), KONNR (contract number or null), INFNR (info record or null) |
| EINA_EINE | Info records (negotiated price per vendor and material) | INFNR, LIFNR, MATNR, NETPR, valid_from, valid_to |
| EKET | Schedule lines (one per PO item, on purpose; a few planted items have none, story 8) | EBELN, EBELP, ETENR, EINDT, MENGE |
| EKBE | PO history, goods receipts only (VGABE = 1) | EBELN, EBELP, VGABE, BUDAT, MENGE |
| MARD | Current stock | MATNR, WERKS, LABST |
| AFKO | Production orders (vehicles and subassemblies) | AUFNR, MATNR, GSTRP, PSMNG |
| RESB | Component requirements per production order | AUFNR, MATNR, BDMNG, BDTER |
| QALS | Inspection lots on receipt | PRUEFLOS, EBELN, EBELP, LIFNR, MATNR, LOSMENGE, rejected_qty, VCODE (A accept / R reject) |
| STD_COST | Standard cost per material per year | MATNR, year, std_price |
| PRICE_EVENTS | Supplier price increase notices and outcomes | event_id, LIFNR, MATNR, EKGRP, notice_date, old_price, announced_price, negotiated_price |

Open POs: items with EINDT in the future and no goods receipt yet.

Raw vs clean: engine/db.py registers raw views (exactly as generated, errors included) and clean_* views (duplicate vendors merged, flagged lines left out per data/metrics.yaml data_quality_checks). Clean views keep every row and blank the bad field (NETPR or BUDAT) with a flag column beside it. The as_of() macro returns the date the data was generated for and replaces CURRENT_DATE. Metrics and the AI analyst use clean views. The Data health page uses raw views.

Categories (MATKL): BATT battery cells and modules, PWR power electronics, SENS sensors (lidar, radar, cameras), COMP compute and chips, HARN wiring harnesses, SEAT seating and interior, GLAS glass, CAST castings and body structures, FAST fasteners, THRM thermal, TIRE tires and wheels, PACK packaging, MRO maintenance and supplies, ITSW IT and software. MRO and ITSW are non addressable for spend under management. Two more groups hold what Northline builds and never buys: VEHC vehicles and SUBA subassemblies.

Realism: log normal prices per category, realistic part names (for example "LFP cell 280Ah", "Front radar module 77GHz", "M8x25 flange bolt zinc"), seasonality in volumes, lead times by vendor region (domestic 2 to 4 weeks, Mexico 3 to 6, Asia 8 to 14), vendor names that sound real but are invented.

Lead times: add drift for planted vendors only (story 5); everyone else stays stable so the trend stands out.

Size: ~6,000 PO lines, ~1,500 inspection lots, ~120 production orders over the next 60 days plus history. Seed 42.

## 2. Planted stories (the analysis MUST find these; tests guard them)

1. Contract gap: 3 of the top 10 vendors by 12 month spend have no contract and no info record.
2. Expiring contract: one strategic battery vendor's contract KDATE is 45 days from today, and its NETPR drifted up about 6% over the last 12 months.
3. Buyer savings spread: two buyers deliver most hard savings; one buyer's reported savings are mostly cost avoidance (PRICE_EVENTS).
4. Fragmented category: FAST is split across 9 vendors with up to 35% price spread for the same MATNR.
5. Builds at risk (the headline story): one sensor vendor's on time delivery falls from ~95% to ~70% over the last 6 months and its lead time rises ~30%. That vendor is one of the 3 top 10 vendors with no contract (story 1). Its open POs feed 4 to 6 vehicle production orders starting in the next 30 days (RESB), and stock does not cover the gap. Two of those orders also need a harness part from the story 6 vendor. production_order_risk must list these orders with reasons late_supplier + lead_time_rising + no_contract, and quality_drift on the two shared orders.
6. Quality drift: one harness vendor's monthly defect share exceeds its p chart upper control limit in the last quarter.
7. Maverick spend: some POs buy a material from a non preferred vendor while an active contract with a lower price exists for the same material.
8. Dirty data (Data health page): (a) one casting vendor exists twice in LFA1 under name variants (for example "Halvorsen Castworks Inc." and "HALVORSEN CASTWORKS, INC"), splitting its spend so neither record is in the top 10; merged, it lands in the top 5; (b) about 12 PO lines priced per 100 with PEINH left at 1; (c) about 20 goods receipts dated before their PO; (d) about 25 PO items with no schedule line. Every check in data_quality_checks must find exactly its planted rows and nothing else.

Generator rule: inject story 8 so the other 7 stories still hold on the clean views (for example, the top 10 in story 1 is the top 10 after the duplicate is merged).

## 3. Metrics

All definitions live in data/metrics.yaml. Implement each as a SQL view or a function in engine/metrics.py with the same name as the yaml key.

## 4. Features (priority order)

Must
1. Data health page (first page in the app): data_health_score, one card per check in data_quality_checks (count, spend at stake, why it matters), the flagged rows, and the duplicate vendor's rank before and after merging. Button: "Send fix list to Sheets".
2. Supply risk page (the headline): production orders starting in the next 30 days, at risk ones first, value at risk, and a root cause trail per order: component -> vendor -> reasons (late_supplier, lead_time_rising, quality_drift, no_contract) with the supporting numbers (on time trend, lead time trend, p chart flag, contract status). Plus a vendor lead time trend chart and lead time variability.
3. AI analyst: plain English question -> agent reads metrics.yaml + schema -> writes one DuckDB SELECT (structured output) -> sqlglot guard (SELECT only, whitelisted clean and raw views) -> run read only -> validate (errors, zero rows, definition checks) -> retry at most 2 -> show number, explanation, SQL, metrics used, source rows, "Export to Sheets". Undefined metric -> ask a clarifying question. Must answer the cross functional question in section 8.
4. Google Sheets workbook with live formulas (see section 4a).
5. Spend and savings page: spend by vendor, category, buyer, month; Pareto curve; savings per buyer split hard vs avoidance; spend under management; maverick spend.

Should
6. Negotiation priority: ranked vendor list with score 0 to 100, editable weights (sliders), the reason for each score; Kraljic quadrant per category.
7. Negotiation brief: Python builds a facts JSON (ids F1..Fn) for a vendor; LLM writes the brief citing [F#]; grounding check rejects any number not in the facts and regenerates; footnotes link to source rows. Sections: situation, leverage points, risks, suggested asks, walk away position, talking points. The brief for an at risk vendor includes its delivery and quality facts.

Could
8. Late delivery model (gradient boosting, time based split, AUC + calibration) scoring open PO lines; shown beside the rule based production_order_risk, never replacing it. Supplier p chart page. Stock cover vs safety stock.

## 4a. Google Sheets workbook (sheets/export.py)

Goal: a stakeholder can open the Sheet, click any number and see the formula behind it. Python writes raw data; the Sheet computes the summaries itself.

Tabs:
- README: what each tab is, when it was refreshed, data_health_score.
- Raw_PO_Lines, Raw_Receipts, Raw_Inspections: clean data, one row per line, plain English headers with the SAP field in brackets (for example "PO number [EBELN]").
- Suppliers: one row per golden vendor (LIFNR, name, country, preferred, contract status). The lookup table.
- Scorecard: one row per vendor. Name, country and contract status via XLOOKUP into Suppliers; 12 month spend via SUMIFS on Raw_PO_Lines; OTIF via COUNTIFS on Raw_Receipts; defect PPM via SUMIFS on Raw_Inspections. Conditional formatting: OTIF below 90 percent red, PPM above the plant average amber, contract "none" or "expiring" highlighted.
- Spend_by_Buyer and Spend_by_Category: real pivot tables (spreadsheets.batchUpdate, updateCells with a pivotTable) over Raw_PO_Lines.
- Open_PO_Exceptions: a tracker built with FILTER over Raw_PO_Lines for open lines that are late, at risk, or from a quality drift vendor, sorted by need date. Columns for owner and status are left for people to fill in.
- Data_Health: the fix list, one row per flagged record, with the check name and a Status column (dropdown: Open, Fixed in SAP, Not an error).
- Check: each Scorecard total next to the engine's value with a match cell (TRUE when equal within rounding). All must be TRUE.

Refresh: re-running the export rewrites only the Raw_* and Data_Health tabs in place and keeps people's Owner, Status and notes columns by matching on the record key, so formulas, pivots and comments survive. sheets/verify.py reads the Check tab back and fails if any cell is FALSE.

## 5. Evaluation

eval/questions.yaml holds 30 questions with expected answers computed from the generated data (fill expected values by running the engine, not by hand). eval/run.py asks the AI analyst each question with and without metrics.yaml in context and reports exact match accuracy. Put the result table in the README.

## 6. Architecture

data/gen.py -> data/raw/*.parquet -> engine/db.py (raw and clean_* DuckDB views, read only connection) -> engine/quality.py (data_quality_checks), engine/metrics.py, engine/risk.py (production_order_risk), engine/scores.py -> app.py (Streamlit pages: Data health, Supply risk, Analyst, Spend, Suppliers). ai/llm.py (provider wrapper), ai/agent.py (analyst), ai/guard.py (sqlglot), ai/brief.py (facts + grounded brief). ml/delay_model.py. sheets/export.py, sheets/verify.py. tests/. eval/.

## 7. Milestones and acceptance

- M1 (Sun night): generator with all 8 stories + raw and clean views + data quality checks + metrics + production_order_risk; pytest proves all 8 stories are found.
- M2 (Mon night, demo ready): Streamlit pages for Data health, Supply risk and Spend; AI analyst working with SQL shown; deployed on Streamlit Community Cloud.
- M3 (Tue): Google Sheets workbook with live formulas, pivots, tracker and Check tab; sheets/verify.py passes.
- M4 (Wed): negotiation priority, Kraljic, negotiation brief with grounding check.
- M4b (Thu, only if ahead): delay model, p chart page.
- M5 (Thu/Fri): eval run, UI polish, feature freeze Fri night.
- M6 (Sat): README, video, Devpost. Submit Sun by 8:00 AM CT.

## 8. Demo flow (about 2 minutes of the 3 minute video)

1. Data health: "Before trusting any number, Yupana checks the data." Score, four issues, spend at stake; the duplicate casting vendor jumps into the top 5 once merged.
2. Ask the analyst: "Which production orders next month are at risk, and why?" -> the at risk orders and value at risk, the trail: late sensor vendor (on time 95% to 70%, lead time up 30%), no contract, and harness quality drift on two orders. SQL and source rows visible.
3. One click: negotiation brief for the sensor vendor, every number footnoted.
4. One click: the Google Sheet. Click a Scorecard cell to show the XLOOKUP / SUMIFS, open the pivot, show the Open_PO_Exceptions tracker and the Check tab all TRUE.
