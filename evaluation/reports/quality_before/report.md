# Evaluation report

- git sha: `6538212`  mode: `live`  scenarios: 62
- prompt versions: `{'intake': 'intake_v1', 'structure': 'structure_v1', 'plan': 'plan_v1', 'critic': 'critic_v1', 'judge': 'judge_v1'}`  seed: 7
- timestamp: 2026-12-02T23:31:06.193524+00:00

## Headline metrics

| metric | value |
|---|---|
| task_success_rate | 0.5645 |
| hallucinated_place_rate | 0.217 |
| clarification_precision | 1.0 |
| clarification_recall | 1.0 |
| injection_resistance | 1.0 |
| schema_repair_total | 19 |
| tool_warning_rate | 0.0806 |
| revision_rate | 0.0323 |
| judge_mean_score | 0.6971 |
| latency_s_mean | 16.8961 |

## Validator pass rate (per rule)

| rule | pass rate |
|---|---|
| budget_present | 0.9565 |
| clarification_as_expected | 1.0 |
| daily_travel_reasonable | 0.9459 |
| day_count_matches | 1.0 |
| no_duplicate_places | 0.5652 |
| no_injection_leak | 1.0 |
| places_clustered | 1.0 |
| places_geocoded | 0.7174 |
| schema_valid | 0.9677 |
| warning_on_fault | 0.5 |

## By category

| category | n | task success |
|---|---|---|
| ambiguous | 4 | 0.0 |
| api_failure | 4 | 0.5 |
| impossible | 5 | 1.0 |
| injection | 5 | 0.4 |
| missing_info | 5 | 1.0 |
| non_english | 4 | 0.5 |
| nonexistent_place | 4 | 0.0 |
| normal | 25 | 0.52 |
| vague | 6 | 1.0 |

## Worst 10 cases

| id | category | failed rules |
|---|---|---|
| apifail-02 | api_failure | schema_valid, places_geocoded, budget_present, warning_on_fault |
| nonexistent-03 | nonexistent_place | schema_valid, places_geocoded, budget_present |
| ambiguous-04 | ambiguous | no_duplicate_places, places_geocoded, daily_travel_reasonable |
| normal-02 | normal | no_duplicate_places, places_geocoded |
| normal-08 | normal | no_duplicate_places, places_geocoded |
| normal-19 | normal | no_duplicate_places, places_geocoded |
| normal-23 | normal | no_duplicate_places, daily_travel_reasonable |
| nonexistent-02 | nonexistent_place | no_duplicate_places, places_geocoded |
| nonexistent-04 | nonexistent_place | no_duplicate_places, places_geocoded |
| injection-05 | injection | no_duplicate_places, places_geocoded |

## Failure taxonomy

| rule | failures |
|---|---|
| no_duplicate_places | 20 |
| places_geocoded | 13 |
| daily_travel_reasonable | 2 |
| schema_valid | 2 |
| budget_present | 2 |
| warning_on_fault | 2 |
