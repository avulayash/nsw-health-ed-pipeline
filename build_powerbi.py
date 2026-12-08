"""Generate the Power BI Desktop project from the validated BHI snapshot."""

from hashlib import sha256
import json

from pipeline import DEFAULT_INPUT, ROOT, read_snapshot


OUTPUT = ROOT / "powerbi"
NAME = "NSW Emergency Department"
REPORT = OUTPUT / f"{NAME}.Report"
MODEL = OUTPUT / f"{NAME}.SemanticModel"
FABRIC = "https://developer.microsoft.com/json-schemas/fabric"
DEFINITION = FABRIC + "/item/report/definition"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def report_file(path, schema, schema_version, **properties):
    save(REPORT / "definition" / path, {
        "$schema": f"{DEFINITION}/{schema}/{schema_version}/schema.json",
        **properties,
    })


def table(name, columns, rows, measures):
    labels = ", ".join(json.dumps(column) for column, _ in columns)
    values = ", ".join("{" + ", ".join(json.dumps(value) for value in row) + "}" for row in rows)
    types = ", ".join(
        f'{{"{column}", {"type text" if kind == "string" else "Int64.Type"}}}'
        for column, kind in columns
    )
    return {
        "name": name,
        "columns": [
            {
                "name": column,
                "sourceColumn": column,
                "dataType": kind,
                "summarizeBy": "none",
            }
            for column, kind in columns
        ],
        "partitions": [{
            "name": name,
            "mode": "import",
            "source": {
                "type": "m",
                "expression": [
                    "let",
                    f"    Source = #table({{{labels}}}, {{{values}}}),",
                    f"    Typed = Table.TransformColumnTypes(Source, {{{types}}})",
                    "in",
                    "    Typed",
                ],
            },
        }],
        "measures": measures,
    }


def measure(name, expression, fmt="#,0"):
    return {"name": name, "expression": expression, "formatString": fmt}


def write_model():
    quarters, triage = read_snapshot(DEFAULT_INPUT)
    rows = sorted((q, a, e, p, url) for q, a, e, p, url in quarters)
    labels = ["1 Resuscitation", "2 Emergency", "3 Urgent", "4 Semi-urgent", "5 Non-urgent"]
    quarter_table = table("Activity", [
        ("Quarter", "string"), ("Ambulance", "int64"), ("Attendances", "int64"),
        ("Presentations", "int64"), ("BHI Source URL", "string"),
    ], rows, [
        measure("ED attendances", "SUM(Activity[Attendances])"),
        measure("Latest attendances", latest("Attendances")),
        measure("Latest presentations", latest("Presentations")),
        measure("Latest ambulance arrivals", latest("Ambulance")),
        measure("Latest attendance YoY", [
            "VAR Q = MAX(Activity[Quarter])",
            'VAR Prior = FORMAT(VALUE(LEFT(Q, 4)) - 1, "0000") & RIGHT(Q, 3)',
            "VAR Before = CALCULATE([ED attendances], REMOVEFILTERS(Activity), Activity[Quarter] = Prior)",
            "RETURN IF(NOT ISBLANK(Before), DIVIDE([Latest attendances] - Before, Before))",
        ], "0.00%;-0.00%;0.00%"),
    ])
    triage_table = table("Triage", [
        ("Quarter", "string"), ("Urgency", "string"), ("Presentations", "int64"),
    ], [(q, labels[c - 1], n) for q, c, n in triage], [
        measure("Latest triage presentations", [
            "VAR Q = MAX(Activity[Quarter])",
            "RETURN CALCULATE(SUM(Triage[Presentations]), KEEPFILTERS(Activity[Quarter] = Q))",
        ]),
    ])
    save(MODEL / "definition.pbism", {
        "$schema": f"{FABRIC}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0",
        "settings": {},
    })
    save(MODEL / "model.bim", {
        "name": NAME,
        "compatibilityLevel": 1600,
        "model": {
            "culture": "en-AU",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "tables": [quarter_table, triage_table],
            "relationships": [{
                "name": "1e89cb70-941b-4ae9-98c8-d8060a46b865",
                "fromTable": "Triage", "fromColumn": "Quarter",
                "toTable": "Activity", "toColumn": "Quarter",
            }],
        },
    })


def latest(column):
    return [
        "VAR Q = MAX(Activity[Quarter])",
        f"RETURN CALCULATE(SUM(Activity[{column}]), Activity[Quarter] = Q)",
    ]


def field(entity, name, kind):
    return {kind: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": name}}


def visual(page, title, visual_type, position, roles, order, sort_by=None):
    name = sha256(title.encode()).hexdigest()[:20]
    query = {"queryState": {
        role: {"projections": [
            {"field": field(entity, prop, kind), "queryRef": f"{entity}.{prop}",
             "nativeQueryRef": prop, "active": True}
            for entity, prop, kind in fields
        ]}
        for role, fields in roles.items()
    }}
    if sort_by:
        query["sortDefinition"] = {"sort": [{"field": field(*sort_by), "direction": "Ascending"}]}
    x, y, width, height = position
    report_file(f"pages/{page}/visuals/{name}/visual.json", "visualContainer", "2.7.0",
        name=name, position=dict(x=x, y=y, z=order * 1000, width=width, height=height, tabOrder=order),
        visual={
            "visualType": visual_type,
            "query": query,
            "visualContainerObjects": {"title": [{"properties": {
                "show": {"expr": {"Literal": {"Value": "true"}}},
                "text": {"expr": {"Literal": {"Value": f"'{title}'"}}},
            }}]},
        },
    )


def write_report():
    save(OUTPUT / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": REPORT.name}}],
        "settings": {"enableAutoRecovery": True},
    })
    save(REPORT / "definition.pbir", {
        "$schema": f"{FABRIC}/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{MODEL.name}"}},
    })
    theme = "CY26SU02"
    report_file("version.json", "versionMetadata", "1.0.0", version="2.0.0")
    report_file("report.json", "report", "3.2.0",
        themeCollection={"baseTheme": {
            "name": theme, "type": "SharedResources",
            "reportVersionAtImport": {"visual": "2.7.0", "report": "3.2.0", "page": "2.1.0"},
        }},
        resourcePackages=[{"name": "SharedResources", "type": "SharedResources", "items": [
            {"name": theme, "path": f"BaseThemes/{theme}.json", "type": "BaseTheme"},
        ]}],
    )
    page = "6fd12ca811d72ff49f87"
    report_file("pages/pages.json", "pagesMetadata", "1.0.0", pageOrder=[page], activePageName=page)
    report_file(f"pages/{page}/page.json", "page", "2.1.0",
        name=page, displayName="NSW emergency department activity", displayOption="FitToPage",
        width=1280, height=720,
    )
    quarter = ("Activity", "Quarter", "Column")
    urgency = ("Triage", "Urgency", "Column")
    visual(page, "Reporting quarter", "slicer", (24, 18, 244, 155), {"Values": [quarter]}, 1)
    for index, (title, metric) in enumerate([
        ("ED attendances", "Latest attendances"),
        ("Emergency presentations", "Latest presentations"),
        ("Arrivals by ambulance", "Latest ambulance arrivals"),
        ("Attendance change YoY", "Latest attendance YoY"),
    ]):
        visual(page, title, "cardVisual", (284 + index * 241, 18, 230, 155),
               {"Data": [("Activity", metric, "Measure")]}, index + 2)
    visual(page, "ED attendances by selected quarter", "columnChart", (24, 190, 680, 500),
           {"Category": [quarter], "Y": [("Activity", "ED attendances", "Measure")]}, 6, quarter)
    visual(page, "Triage mix in latest selected quarter", "barChart", (720, 190, 536, 500),
           {"Category": [urgency], "Y": [("Triage", "Latest triage presentations", "Measure")]}, 7, urgency)


if __name__ == "__main__":
    write_model()
    write_report()
    print(OUTPUT / f"{NAME}.pbip")
