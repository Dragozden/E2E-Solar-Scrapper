-- Compare URL sets AND cardinalities, even for empty or duplicated data.
WITH original AS (
    SELECT source_url, COUNT(*) AS n
    FROM {{ ref('panel_technical_comparison') }} GROUP BY source_url
), classified AS (
    SELECT source_url, COUNT(*) AS n
    FROM {{ ref('panel_technical_quality') }} GROUP BY source_url
)
SELECT o.source_url AS original_url, c.source_url AS classified_url
FROM original o FULL OUTER JOIN classified c ON o.source_url = c.source_url
WHERE o.source_url IS NULL OR c.source_url IS NULL OR o.n <> 1 OR c.n <> 1
