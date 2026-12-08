"""Render the NSW ED dashboard from SQLite or Databricks gold query results."""

from contextlib import closing
from html import escape
import sqlite3

from pipeline import DEFAULT_DATABASE, ROOT


def render_dashboard(activity, triage):
    latest = activity[-1]
    latest_triage = [row for row in triage if row["quarter"] == latest["quarter"]]
    peak = max(row["attendances"] for row in activity)

    def attendance_bar(row):
        label = escape(row["quarter"])
        count = row["attendances"]
        return (
            f'<div class="bar"><span>{label}</span>'
            f'<meter min="0" max="{peak}" value="{count}" aria-label="{label} attendances"></meter>'
            f'<strong>{count:,}</strong></div>'
        )

    def activity_row(row):
        change = row["attendances_yoy_pct"]
        change_text = "—" if change is None else f"{change:+.2f}%"
        return (
            f'<tr><th scope="row">{escape(row["quarter"])}</th>'
            f'<td>{row["attendances"]:,}</td><td>{row["presentations"]:,}</td>'
            f'<td>{row["ambulance_arrivals"]:,}</td><td>{change_text}</td></tr>'
        )

    bars = "".join(attendance_bar(row) for row in activity)
    rows = "".join(activity_row(row) for row in activity)
    mix = "".join(
        f'<li><span>{escape(row["urgency"])}</span><strong>{row["presentations"]:,}</strong>'
        f'<span>{"—" if row["share_pct"] is None else f"{row["share_pct"]:.2f}%"}</span></li>'
        for row in latest_triage
    )
    sources = " · ".join(
        f'<a href="{escape(url, quote=True)}">BHI report for {escape(quarter)}</a>'
        for url, quarter in {row["source_url"]: row["quarter"] for row in activity}.items()
    )
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NSW emergency department activity</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #eef4f4; color: #153136; font: 16px/1.5 system-ui, sans-serif; }}
  main {{ max-width: 1060px; margin: auto; padding: clamp(16px, 5vw, 50px); }}
  h1 {{ font-size: clamp(1.9rem, 5vw, 3.5rem); line-height: 1.04; letter-spacing: -.05em; margin: .4em 0; }}
  h2 {{ font-size: 1.15rem; margin: 0 0 1rem; }}
  p {{ color: #3e6066; }}
  .cards, .panels {{ display: grid; gap: 14px; margin: 20px 0; }}
  .cards {{ grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); }}
  .panels {{ grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); }}
  section, .card {{ background: white; border: 1px solid #d3e3e4; border-radius: 14px; padding: 18px; }}
  .card strong {{ font-size: 1.9rem; display: block; color: #075f60; }}
  .bar {{ display: grid; grid-template-columns: 4.5rem 1fr 5rem; align-items: center; gap: 8px; margin: .62rem 0; }}
  meter {{ width: 100%; accent-color: #147a78; }}
  meter::-webkit-meter-optimum-value {{ background: #147a78; }}
  ul {{ padding: 0; margin: 0; list-style: none; }}
  li {{ display: grid; grid-template-columns: 1fr auto 4.2rem; gap: 8px; padding: .28rem 0; }}
  .bar strong, li span:last-child, td {{ text-align: right; }}
  .table {{ overflow-x: auto; }}
  table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
  th, td {{ padding: .6rem; border-bottom: 1px solid #d3e3e4; }}
  th {{ text-align: left; }}
  a {{ color: #075f60; }}
</style>
<main>
  <header>
    <p>NSW public hospital reporting · Latest included quarter {escape(latest["quarter"])}</p>
    <h1>Emergency department activity</h1>
    <p>Selected statewide quarters from the Bureau of Health Information.</p>
  </header>
  <div class="cards">
    <div class="card">ED attendances<strong>{latest["attendances"]:,}</strong></div>
    <div class="card">Emergency presentations<strong>{latest["presentations"]:,}</strong></div>
    <div class="card">Arrivals by ambulance<strong>{latest["ambulance_arrivals"]:,}</strong></div>
  </div>
  <div class="panels">
    <section><h2>Attendances by quarter</h2>{bars}</section>
    <section><h2>Triage mix · {escape(latest["quarter"])}</h2><ul>{mix}</ul></section>
  </div>
  <section class="table">
    <h2>Quarterly activity</h2>
    <table><thead><tr><th scope="col">Quarter</th><th scope="col">Attendances</th>
      <th scope="col">Presentations</th><th scope="col">Ambulance arrivals</th>
      <th scope="col">Attendances YoY</th></tr></thead><tbody>{rows}</tbody></table>
    <p>Year-on-year changes match the same calendar quarter. A dash indicates a missing comparison.</p>
  </section>
  <footer><p>Source · NSW Bureau of Health Information, Healthcare Quarterly · {sources}</p></footer>
</main>
</html>
"""


def main():
    uri = DEFAULT_DATABASE.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        activity = db.execute("SELECT * FROM quarterly_activity ORDER BY quarter").fetchall()
        triage = db.execute("SELECT * FROM quarterly_triage_mix ORDER BY quarter, category").fetchall()
    path = ROOT / "output" / "dashboard.html"
    path.write_text(render_dashboard(activity, triage), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
