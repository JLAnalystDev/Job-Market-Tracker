-- Q1: Top skills PH-wide vs Metro Cebu (count and percent of core jobs)
WITH core_totals AS (
    SELECT
        COUNT(*) AS ph_n,
        SUM(CASE WHEN region = 'Metro Cebu' THEN 1 ELSE 0 END) AS metro_cebu_n
    FROM jobs
    WHERE is_core_data_role = 1
),
skill_counts AS (
    SELECT
        s.skill_name,
        COUNT(DISTINCT j.job_id) AS ph_skill_n,
        COUNT(DISTINCT CASE
            WHEN j.region = 'Metro Cebu' THEN j.job_id
        END) AS metro_cebu_skill_n
    FROM jobs AS j
    JOIN job_skills AS js ON js.job_id = j.job_id
    JOIN skills AS s ON s.skill_id = js.skill_id
    WHERE j.is_core_data_role = 1
    GROUP BY s.skill_name
),
ranked AS (
    SELECT
        skill_name,
        ph_skill_n,
        metro_cebu_skill_n,
        ROW_NUMBER() OVER (ORDER BY ph_skill_n DESC, skill_name) AS ph_rank,
        ROW_NUMBER() OVER (
            ORDER BY metro_cebu_skill_n DESC, skill_name
        ) AS metro_cebu_rank
    FROM skill_counts
)
SELECT
    r.skill_name,
    r.ph_skill_n,
    ROUND(100.0 * r.ph_skill_n / NULLIF(t.ph_n, 0), 1) AS ph_pct,
    t.ph_n,
    r.metro_cebu_skill_n,
    ROUND(
        100.0 * r.metro_cebu_skill_n / NULLIF(t.metro_cebu_n, 0),
        1
    ) AS metro_cebu_pct,
    t.metro_cebu_n,
    CASE
        WHEN r.ph_skill_n < 15 OR r.metro_cebu_skill_n < 15 THEN 1
        ELSE 0
    END AS small_sample
FROM ranked AS r
CROSS JOIN core_totals AS t
WHERE r.ph_rank <= 15
   OR (r.metro_cebu_rank <= 15 AND r.metro_cebu_skill_n > 0)
ORDER BY r.ph_rank, r.skill_name;

-- Q2: Salary by region (monthly min/max median, min, max, n, and coverage)
WITH core AS (
    SELECT
        COALESCE(region, 'Unknown') AS region,
        has_salary,
        salary_monthly_min AS salary_min,
        salary_monthly_max AS salary_max
    FROM jobs
    WHERE is_core_data_role = 1
),
region_totals AS (
    SELECT
        region,
        COUNT(*) AS total_n,
        SUM(CASE WHEN has_salary = 1 THEN 1 ELSE 0 END) AS salaried_n
    FROM core
    GROUP BY region
),
salary_values AS (
    SELECT region, 'salary_min' AS salary_field, salary_min AS amount
    FROM core
    WHERE has_salary = 1 AND salary_min IS NOT NULL
    UNION ALL
    SELECT region, 'salary_max' AS salary_field, salary_max AS amount
    FROM core
    WHERE has_salary = 1 AND salary_max IS NOT NULL
),
ranked_salary AS (
    SELECT
        region,
        salary_field,
        amount,
        ROW_NUMBER() OVER (
            PARTITION BY region, salary_field ORDER BY amount
        ) AS value_rank,
        COUNT(*) OVER (
            PARTITION BY region, salary_field
        ) AS value_n
    FROM salary_values
),
salary_stats AS (
    SELECT
        region,
        salary_field,
        COUNT(*) AS n,
        AVG(CASE
            WHEN value_rank IN (
                CAST((value_n + 1) / 2 AS INTEGER),
                CAST((value_n + 2) / 2 AS INTEGER)
            ) THEN amount
        END) AS median_salary,
        MIN(amount) AS min_salary,
        MAX(amount) AS max_salary
    FROM ranked_salary
    GROUP BY region, salary_field
),
salary_fields AS (
    SELECT 'salary_min' AS salary_field
    UNION ALL
    SELECT 'salary_max' AS salary_field
)
SELECT
    t.region,
    f.salary_field,
    s.median_salary,
    s.min_salary,
    s.max_salary,
    COALESCE(s.n, 0) AS n,
    t.total_n,
    t.salaried_n,
    ROUND(100.0 * t.salaried_n / NULLIF(t.total_n, 0), 1) AS coverage_pct,
    CASE WHEN COALESCE(s.n, 0) < 15 THEN 1 ELSE 0 END AS small_sample
FROM region_totals AS t
CROSS JOIN salary_fields AS f
LEFT JOIN salary_stats AS s
    ON s.region = t.region
   AND s.salary_field = f.salary_field
ORDER BY t.region, f.salary_field;

-- Q3: Average monthly salary by skill (at least five salaried core jobs)
WITH core_salary AS (
    SELECT
        j.job_id,
        CASE
            WHEN j.salary_monthly_min IS NOT NULL
             AND j.salary_monthly_max IS NOT NULL
                THEN (j.salary_monthly_min + j.salary_monthly_max) / 2.0
            ELSE COALESCE(j.salary_monthly_min, j.salary_monthly_max)
        END AS monthly_salary
    FROM jobs AS j
    WHERE j.is_core_data_role = 1
      AND j.has_salary = 1
),
skill_salary AS (
    SELECT
        s.skill_name,
        cs.job_id,
        cs.monthly_salary
    FROM core_salary AS cs
    JOIN job_skills AS js ON js.job_id = cs.job_id
    JOIN skills AS s ON s.skill_id = js.skill_id
    WHERE cs.monthly_salary IS NOT NULL
)
SELECT
    skill_name,
    COUNT(DISTINCT job_id) AS n,
    ROUND(AVG(monthly_salary), 2) AS avg_monthly_salary,
    CASE
        WHEN COUNT(DISTINCT job_id) < 15 THEN 1
        ELSE 0
    END AS small_sample
FROM skill_salary
GROUP BY skill_name
HAVING COUNT(DISTINCT job_id) >= 5
ORDER BY avg_monthly_salary DESC, n DESC, skill_name;

-- Q4: Work arrangement split overall and by region (count and share)
WITH core AS (
    SELECT
        COALESCE(region, 'Unknown') AS region,
        COALESCE(NULLIF(TRIM(work_arrangement), ''), 'Unknown') AS work_arrangement
    FROM jobs
    WHERE is_core_data_role = 1
),
arrangement_counts AS (
    SELECT
        'Overall' AS scope,
        'All regions' AS region,
        work_arrangement,
        COUNT(*) AS n
    FROM core
    GROUP BY work_arrangement
    UNION ALL
    SELECT
        'By region' AS scope,
        region,
        work_arrangement,
        COUNT(*) AS n
    FROM core
    GROUP BY region, work_arrangement
)
SELECT
    scope,
    region,
    work_arrangement,
    n,
    SUM(n) OVER (PARTITION BY scope, region) AS total_n,
    ROUND(
        100.0 * n / NULLIF(SUM(n) OVER (PARTITION BY scope, region), 0),
        1
    ) AS share_pct,
    CASE WHEN n < 15 THEN 1 ELSE 0 END AS small_sample
FROM arrangement_counts
ORDER BY scope, region, n DESC, work_arrangement;

-- Q5: Top core-role titles and hiring companies
WITH title_counts AS (
    SELECT title_clean AS item, COUNT(*) AS n
    FROM jobs
    WHERE is_core_data_role = 1
      AND title_clean IS NOT NULL
      AND TRIM(title_clean) <> ''
    GROUP BY title_clean
),
company_counts AS (
    SELECT company AS item, COUNT(*) AS n
    FROM jobs
    WHERE is_core_data_role = 1
      AND company IS NOT NULL
      AND TRIM(company) <> ''
    GROUP BY company
),
ranked AS (
    SELECT
        'Top titles' AS list_type,
        item,
        n,
        ROW_NUMBER() OVER (ORDER BY n DESC, item) AS rank
    FROM title_counts
    UNION ALL
    SELECT
        'Top companies' AS list_type,
        item,
        n,
        ROW_NUMBER() OVER (ORDER BY n DESC, item) AS rank
    FROM company_counts
)
SELECT list_type, item, n
FROM ranked
WHERE rank <= 10
ORDER BY list_type, rank;

-- Q6: All-job and core-job counts for Naga Cebu, Naga Bicol, and Metro Cebu
SELECT
    'Naga Cebu' AS area,
    SUM(CASE WHEN is_naga = 1 THEN 1 ELSE 0 END) AS all_jobs_n,
    SUM(CASE
        WHEN is_naga = 1 AND is_core_data_role = 1 THEN 1 ELSE 0
    END) AS core_jobs_n
FROM jobs
UNION ALL
SELECT
    'Naga Bicol',
    SUM(CASE WHEN is_naga_bicol = 1 THEN 1 ELSE 0 END),
    SUM(CASE
        WHEN is_naga_bicol = 1 AND is_core_data_role = 1 THEN 1 ELSE 0
    END)
FROM jobs
UNION ALL
SELECT
    'Metro Cebu',
    SUM(CASE WHEN is_metro_cebu = 1 THEN 1 ELSE 0 END),
    SUM(CASE
        WHEN is_metro_cebu = 1 AND is_core_data_role = 1 THEN 1 ELSE 0
    END)
FROM jobs;

-- Q7: Weekly core-role posting volume by posted date and first-seen date
WITH posting_dates AS (
    SELECT 'posted_date' AS date_basis, posted_date AS posting_date
    FROM jobs
    WHERE is_core_data_role = 1
      AND posted_date IS NOT NULL
      AND date(posted_date) IS NOT NULL
    UNION ALL
    SELECT 'first_seen_date' AS date_basis, first_seen_date AS posting_date
    FROM jobs
    WHERE is_core_data_role = 1
      AND first_seen_date IS NOT NULL
      AND date(first_seen_date) IS NOT NULL
)
SELECT
    date_basis,
    date(
        posting_date,
        '-' || ((CAST(strftime('%w', posting_date) AS INTEGER) + 6) % 7)
            || ' days'
    ) AS week_start,
    COUNT(*) AS n
FROM posting_dates
GROUP BY date_basis, week_start
ORDER BY date_basis, week_start;

-- Q8: Applicant count by fresh-graduate title vs other core-role titles
WITH experience_groups AS (
    SELECT
        CASE
            WHEN LOWER(COALESCE(title, '')) LIKE '%fresh grad%'
              OR LOWER(COALESCE(title, '')) LIKE '%fresh graduate%'
                THEN 'Fresh grad titles'
            ELSE 'Other titles'
        END AS experience_level,
        applicant_count
    FROM jobs
    WHERE is_core_data_role = 1
),
ranked_applicants AS (
    SELECT
        experience_level,
        applicant_count,
        ROW_NUMBER() OVER (
            PARTITION BY experience_level ORDER BY applicant_count
        ) AS applicant_rank,
        COUNT(applicant_count) OVER (
            PARTITION BY experience_level
        ) AS applicant_n
    FROM experience_groups
)
SELECT
    experience_level,
    COUNT(*) AS n,
    COUNT(applicant_count) AS applicant_n,
    ROUND(AVG(applicant_count), 2) AS avg_applicant_count,
    AVG(CASE
        WHEN applicant_count IS NOT NULL
         AND applicant_rank IN (
             CAST((applicant_n + 1) / 2 AS INTEGER),
             CAST((applicant_n + 2) / 2 AS INTEGER)
         ) THEN applicant_count
    END) AS median_applicant_count
FROM ranked_applicants
GROUP BY experience_level
ORDER BY experience_level;

-- Q9: Latest weekly PH and Cebu search totals and Cebu share of PH total
WITH weekly_snapshots AS (
    SELECT
        date(
            collected_date,
            '-' || ((CAST(strftime('%w', collected_date) AS INTEGER) + 6) % 7)
                || ' days'
        ) AS week_start,
        collected_date AS snapshot_date,
        term,
        LOWER(location) AS location,
        total,
        ROW_NUMBER() OVER (
            PARTITION BY
                date(
                    collected_date,
                    '-' || ((CAST(strftime('%w', collected_date) AS INTEGER) + 6) % 7)
                        || ' days'
                ),
                term,
                LOWER(location)
            ORDER BY collected_date DESC, rowid DESC
        ) AS snapshot_rank
    FROM search_totals
    WHERE collected_date IS NOT NULL
      AND date(collected_date) IS NOT NULL
      AND total IS NOT NULL
      AND LOWER(location) IN ('ph', 'cebu')
),
latest_snapshots AS (
    SELECT week_start, snapshot_date, term, location, total
    FROM weekly_snapshots
    WHERE snapshot_rank = 1
),
weekly_totals AS (
    SELECT
        week_start,
        term,
        MAX(CASE WHEN location = 'ph' THEN total END) AS ph_total,
        MAX(CASE WHEN location = 'ph' THEN snapshot_date END) AS ph_snapshot_date,
        MAX(CASE WHEN location = 'cebu' THEN total END) AS cebu_total,
        MAX(CASE WHEN location = 'cebu' THEN snapshot_date END) AS cebu_snapshot_date
    FROM latest_snapshots
    GROUP BY week_start, term
)
SELECT
    week_start,
    term,
    ph_total,
    ph_snapshot_date,
    cebu_total,
    cebu_snapshot_date,
    ROUND(100.0 * cebu_total / NULLIF(ph_total, 0), 1) AS cebu_share_pct
FROM weekly_totals
ORDER BY week_start, term;
