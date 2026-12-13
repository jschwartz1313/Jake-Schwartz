-- One calendar year per connection. Keep all uses until the last SELECT.
CREATE TABLE observations (
    id INTEGER NOT NULL, kind TEXT, parent TEXT, buildings REAL,
    area REAL, reported_area REAL, eui REAL, boundary TEXT,
    months TEXT, gaps TEXT, overlaps TEXT, meters TEXT, long_entry TEXT
);
CREATE TABLE parents (id INTEGER PRIMARY KEY);

-- @after_load
-- Collapse exact matches in the analytic fields. Quarantine every conflicting
-- property-year, even when one version has an out-of-cohort property type.
CREATE TABLE variants AS SELECT DISTINCT * FROM observations;
CREATE TABLE conflicts AS SELECT id FROM variants GROUP BY id HAVING count(*) > 1;
CREATE UNIQUE INDEX conflicts_by_id ON conflicts(id);

CREATE VIEW peers AS
SELECT v.*,
       CASE WHEN p.id IS NOT NULL THEN 1 ELSE 0 END AS referenced,
       CASE WHEN eui IS NULL THEN 'EUI_MISSING'
            WHEN eui = 0 THEN 'EUI_ZERO'
            WHEN eui < 0 THEN 'EUI_NEGATIVE'
            ELSE 'VALID' END AS reading
FROM variants v
LEFT JOIN parents p USING (id)
LEFT JOIN conflicts x USING (id)
WHERE x.id IS NULL AND v.kind IN ('Multifamily Housing', 'Office');

-- A tie never depends on order of receipt. This rank is a snapshot-local
-- locator used in the exported review queue instead of a property identifier.
CREATE VIEW ranked AS
SELECT *, row_number() OVER (PARTITION BY kind ORDER BY eui DESC, id) AS raw_rank
FROM peers WHERE reading = 'VALID';
