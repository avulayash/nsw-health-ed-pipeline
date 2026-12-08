# Databricks notebook source
from pathlib import Path
import re
import sys

for parameter in ("stage", "project_path", "catalog", "schema"):
    dbutils.widgets.text(parameter, "")

stage = dbutils.widgets.get("stage")
root = Path(dbutils.widgets.get("project_path"))
sys.path.insert(0, str(root))

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
for identifier in (catalog, schema):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifier):
        raise ValueError("Use catalog and schema names with letters, digits and underscores")
namespace = f"`{catalog}`.`{schema}`"

# COMMAND ----------

if stage == "ingest":
    from pipeline import read_snapshot

    quarters, triage = read_snapshot(root / "data" / "bhi_ed_activity.json")
    counts = {}
    for quarter, category, count in triage:
        counts.setdefault(quarter, []).append(count)
    bronze = spark.createDataFrame(
        [(*row, counts[row[0]]) for row in quarters],
        "quarter string, ambulance_arrivals long, attendances long, "
        "presentations long, source_url string, triage_counts array<long>",
    )
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {namespace}")
    bronze.write.format("delta").mode("overwrite").saveAsTable(f"{namespace}.bronze_ed_reports")

# COMMAND ----------

if stage == "transform":
    spark.sql(f"""
        CREATE OR REPLACE TABLE {namespace}.silver_ed_quarters USING DELTA AS
        SELECT quarter,
               make_date(CAST(substr(quarter, 1, 4) AS INT),
                         3 * CAST(substr(quarter, 7, 1) AS INT) - 2, 1) AS quarter_start,
               ambulance_arrivals, attendances, presentations, source_url, triage_counts
        FROM {namespace}.bronze_ed_reports
    """)
    spark.sql(f"""
        CREATE OR REPLACE VIEW {namespace}.gold_quarterly_activity AS
        SELECT q.quarter, q.attendances, q.presentations, q.ambulance_arrivals,
               ROUND(100.0 * q.ambulance_arrivals / q.attendances, 2) AS ambulance_share_pct,
               q.attendances - p.attendances AS attendances_yoy_change,
               ROUND(100.0 * (q.attendances - p.attendances) / p.attendances, 2)
                   AS attendances_yoy_pct,
               q.source_url
        FROM {namespace}.silver_ed_quarters q
        LEFT JOIN {namespace}.silver_ed_quarters p
          ON p.quarter_start = add_months(q.quarter_start, -12)
    """)
    spark.sql(f"""
        CREATE OR REPLACE VIEW {namespace}.gold_quarterly_triage_mix AS
        SELECT q.quarter, t.position + 1 AS category,
               element_at(array('Resuscitation', 'Emergency', 'Urgent', 'Semi-urgent', 'Non-urgent'),
                          t.position + 1) AS urgency,
               t.presentation_count AS presentations,
               ROUND(100.0 * t.presentation_count / NULLIF(q.presentations, 0), 2) AS share_pct
        FROM {namespace}.silver_ed_quarters q
        LATERAL VIEW posexplode(q.triage_counts) t AS position, presentation_count
    """)

# COMMAND ----------

if stage == "dashboard":
    from dashboard import render_dashboard

    activity = spark.table(f"{namespace}.gold_quarterly_activity").orderBy("quarter")
    triage = spark.table(f"{namespace}.gold_quarterly_triage_mix").orderBy("quarter", "category")
    displayHTML(render_dashboard(
        [row.asDict() for row in activity.collect()],
        [row.asDict() for row in triage.collect()],
    ))
elif stage not in {"ingest", "transform"}:
    raise ValueError("Unknown pipeline stage")
