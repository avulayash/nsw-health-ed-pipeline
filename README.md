# NSW Health emergency department data pipeline

This project loads real NSW Bureau of Health Information (BHI) emergency department activity into a Databricks lakehouse and renders a dashboard from the analytics views. It includes a local SQLite mode for running the same reporting workflow with Python alone.

## Data and coverage

The input contains statewide aggregate counts for four selected quarters. The two BHI releases each publish a current-quarter and prior-year comparison, yielding 2024 Q4, 2025 Q1, 2025 Q4 and 2026 Q1. The snapshot covers ED attendances, emergency presentations, ambulance arrivals and presentations by the five triage categories. It contains no patient-level or individual hospital records.

- [BHI Healthcare Quarterly, October to December 2025, ED activity table](https://www.bhi.nsw.gov.au/__data/assets/pdf_file/0003/1039935/BHI_HQ63_Oct-Dec2025_Report.pdf#page=30)
- [BHI Healthcare Quarterly, January to March 2026, ED activity table](https://www.bhi.nsw.gov.au/__data/assets/pdf_file/0003/1052787/BHI_HQ64_JanMar2026_Report.pdf#page=35)
- [BHI downloadable data, including historical hospital and district workbooks](https://www.bhi.nsw.gov.au/downloadable-data)

The JSON snapshot is a manual transcription of published aggregate figures for study and training. The pipeline reads it offline. To add periods, add verified BHI rows in the same format and retain existing quarters in the input. Each run publishes a full replacement snapshot. BHI's Data Portal may revise previously published counts. Consult the reports and BHI reuse conditions before redistribution.

## Run locally

From this folder, with Python 3.10 or newer:

```powershell
python pipeline.py
python dashboard.py
Start-Process .\output\dashboard.html
```

The loader validates quarter keys, nonnegative integer counts, attendance bounds and triage reconciliation before replacing the SQLite tables in a transaction. The SQL views expose year-on-year attendance comparisons and triage shares. See [the analysis report](REPORT.md) for the findings and definitions.

## Open in Power BI Desktop

The Power BI Desktop report is available as [NSW Emergency Department.pbip](powerbi/NSW%20Emergency%20Department.pbip). Keep the adjacent report and semantic model folders with the project file. Open it in Power BI Desktop and select **Refresh** to load the embedded snapshot if prompted or if visuals show no data. The quarter slicer filters the attendance chart, and the KPI cards and triage chart use the latest selected quarter. Run `python build_powerbi.py` to regenerate the report and model from the JSON input. This replaces the generated definitions, including any edits saved to them in Desktop.

## Run on Databricks

Use an authenticated Databricks CLI profile, a Unity Catalog workspace with serverless Jobs compute, and a catalog where the run identity can create a schema and manage its tables and views. Use a dedicated schema. Set its name with `BUNDLE_VAR_schema` when needed.

```powershell
databricks auth login --host https://YOUR-WORKSPACE --profile nsw-ed
$env:BUNDLE_VAR_catalog = "main"
databricks bundle validate -t dev --profile nsw-ed
databricks bundle deploy -t dev --profile nsw-ed
databricks bundle run ed_pipeline -t dev --profile nsw-ed
```

The bundle deploys one Lakeflow Job with three dependent tasks.

1. **Ingest.** Read and validate the bundled BHI snapshot, then publish it to the Bronze Delta table with source URLs.
2. **Transform.** Materialize the validated Silver quarter table and expose Gold views for quarterly activity and triage mix.
3. **Dashboard.** Query the Gold views and render the dashboard in the Databricks job run. Open the **dashboard** task's notebook output to view it.

For an AI/BI dashboard in the Databricks workspace, attach a SQL warehouse and use these Gold views as dashboard datasets. The example uses the bundle defaults.

```sql
SELECT * FROM main.nsw_health_ed.gold_quarterly_activity ORDER BY quarter;
SELECT * FROM main.nsw_health_ed.gold_quarterly_triage_mix ORDER BY quarter, category;
```

The included HTML dashboard and the notebook output use the same renderer. The AI/BI dashboard setup is optional and requires creating the dashboard in your workspace.
