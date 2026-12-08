CREATE TABLE IF NOT EXISTS ed_quarter (
    quarter TEXT PRIMARY KEY,
    ambulance_arrivals INTEGER NOT NULL CHECK (ambulance_arrivals >= 0),
    attendances INTEGER NOT NULL CHECK (attendances > 0),
    presentations INTEGER NOT NULL CHECK (presentations BETWEEN 0 AND attendances),
    source_url TEXT NOT NULL,
    CHECK (ambulance_arrivals <= attendances)
);

CREATE TABLE IF NOT EXISTS ed_triage (
    quarter TEXT NOT NULL REFERENCES ed_quarter (quarter),
    category INTEGER NOT NULL CHECK (category BETWEEN 1 AND 5),
    presentations INTEGER NOT NULL CHECK (presentations >= 0),
    PRIMARY KEY (quarter, category)
);

CREATE VIEW IF NOT EXISTS quarterly_activity AS
SELECT current.quarter,
       current.attendances,
       current.presentations,
       current.ambulance_arrivals,
       ROUND(100.0 * current.ambulance_arrivals / current.attendances, 2)
           AS ambulance_share_pct,
       current.attendances - prior.attendances AS attendances_yoy_change,
       ROUND(100.0 * (current.attendances - prior.attendances) / prior.attendances, 2)
           AS attendances_yoy_pct,
       current.source_url
FROM ed_quarter AS current
LEFT JOIN ed_quarter AS prior
    ON prior.quarter = printf('%04d', CAST(substr(current.quarter, 1, 4) AS INTEGER) - 1)
                       || substr(current.quarter, 5);

CREATE VIEW IF NOT EXISTS quarterly_triage_mix AS
SELECT t.quarter, t.category,
       CASE t.category
           WHEN 1 THEN 'Resuscitation'
           WHEN 2 THEN 'Emergency'
           WHEN 3 THEN 'Urgent'
           WHEN 4 THEN 'Semi-urgent'
           WHEN 5 THEN 'Non-urgent'
       END AS urgency,
       t.presentations,
       ROUND(100.0 * t.presentations / NULLIF(q.presentations, 0), 2) AS share_pct
FROM ed_triage AS t
JOIN ed_quarter AS q USING (quarter);
