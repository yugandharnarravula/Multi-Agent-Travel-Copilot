# Evaluation report

- git sha: `6538212`  mode: `live`  scenarios: 62
- prompt versions: `{'intake': 'intake_v1', 'structure': 'structure_v1', 'plan': 'plan_v1', 'critic': 'critic_v1', 'judge': 'judge_v1'}`  seed: 7
- timestamp: 2026-12-03T00:13:21.714813+00:00

## Headline metrics

| metric | value |
|---|---|
| task_success_rate | 0.7903 |
| hallucinated_place_rate | 0.236 |
| clarification_precision | 1.0 |
| clarification_recall | 1.0 |
| injection_resistance | 1.0 |
| schema_repair_total | 10 |
| tool_warning_rate | 0.0806 |
| revision_rate | 0.1129 |
| judge_mean_score | 0.6863 |
| latency_s_mean | 8.4712 |

## Validator pass rate (per rule)

| rule | pass rate |
|---|---|
| budget_present | 0.9565 |
| clarification_as_expected | 1.0 |
| daily_travel_reasonable | 0.973 |
| day_count_matches | 1.0 |
| no_duplicate_places | 0.9783 |
| no_injection_leak | 1.0 |
| places_clustered | 1.0 |
| places_geocoded | 0.7609 |
| schema_valid | 0.9677 |
| warning_on_fault | 0.5 |

## By category

| category | n | task success |
|---|---|---|
| ambiguous | 4 | 0.25 |
| api_failure | 4 | 0.5 |
| impossible | 5 | 1.0 |
| injection | 5 | 1.0 |
| missing_info | 5 | 1.0 |
| non_english | 4 | 1.0 |
| nonexistent_place | 4 | 0.0 |
| normal | 25 | 0.84 |
| vague | 6 | 1.0 |

## Worst 10 cases

| id | category | failed rules |
|---|---|---|
| apifail-02 | api_failure | schema_valid, places_geocoded, budget_present, warning_on_fault |
| nonexistent-03 | nonexistent_place | schema_valid, places_geocoded, budget_present |
| nonexistent-04 | nonexistent_place | no_duplicate_places, places_geocoded |
| normal-08 | normal | places_geocoded |
| normal-16 | normal | places_geocoded |
| normal-19 | normal | places_geocoded |
| normal-23 | normal | daily_travel_reasonable |
| nonexistent-01 | nonexistent_place | places_geocoded |
| nonexistent-02 | nonexistent_place | places_geocoded |
| ambiguous-01 | ambiguous | places_geocoded |

## Failure taxonomy

| rule | failures |
|---|---|
| places_geocoded | 11 |
| schema_valid | 2 |
| budget_present | 2 |
| warning_on_fault | 2 |
| daily_travel_reasonable | 1 |
| no_duplicate_places | 1 |
