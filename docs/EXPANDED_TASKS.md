# Expanded task pilot

Keep staging on the previous branch until tests pass and the operator has securely backed up the existing CSV. No participant collection until institutional/instructor approval and approved consent are in place.

## Rollout

1. Run `python -m unittest discover -s tests -v` from this branch.
2. Deploy this branch to the staging service only, with `AGENTSENTRY_EXPANDED_TASKS=0` (or unset).
3. With the staging database connection configured privately, run `python -m app.study_admin init` once to add the task column. This is additive and defaults historical records to `legacy`. Never put the database URL in logs or GitHub.
4. Set `AGENTSENTRY_EXPANDED_TASKS=1` after migration succeeds. Verify a supervised smoke trial for each difficulty. Keep smoke trials separate from analysis.
5. Use the private enrollment page to issue codes and disable it after use. Assign task levels externally, recording assignment in a private protocol sheet; the enrollment form asks testers to choose the assigned task. The code labels the traffic group, not difficulty. Do not change the task during a trial.

## Suggested balanced pilot

If only two approved human participants are available, each may perform all three tasks, giving six human sessions but only two independent people. Use comparable browser settings and identical task instructions across groups. A small exploratory pilot can report descriptive completion time, completion count and observed event counts by task and traffic group, not generalizable classification accuracy. Do not count repeated sessions as independent participants. Keep old `legacy` results separate from new task levels.

## Known limitations

The confirm_v2 protocol captures telemetry on catalog and detail pages. Event delivery remains best effort, especially during navigation and final submission. A confirmed incorrect answer has a completion timestamp and success=false; an unfinished trial has no completion timestamp. The open_v1 protocol auto-completed upon opening the target and tracked catalog pages only; exclude those earlier smoke tests from final comparisons. The existing admin summary pools difficulty levels; use the CSV task column for stratified analysis. The new code has not been validated against the deployed PostgreSQL instance.

## Final protocol rollout

The startup command `python -m app.study_admin init && gunicorn app.app:app --bind 0.0.0.0:$PORT` adds the protocol column without deleting old records. Verify build tests and initialization logs. Run fresh smoke tests (including an incorrect confirmation), export them, and record their trial IDs privately for exclusion. Freeze the commit and task instructions before actual data collection. Do not infer classification accuracy from this pilot. Assign comparable tasks and browser conditions across groups; record browser/agent versions, repetitions and time limits in a private protocol sheet. Human participation requires approved procedures and consent.

## Final experiment enrollment and exports

Before enrolling participants, verify the latest build tests and startup database migration. Generate a fresh human pack once, distribute the 18 codes securely, and keep its batch ID. Older codes and trials are unclassified; do not use older codes for the final study. The new human pack binds each code to a participant alias, assigned difficulty, order and batch. The coordinator must still supervise order and use of the assigned codes; the application checks difficulty but does not verify the identity of the person or enforce the order. Participant aliases are unique within a batch, so use (batch_id, participant_id) for repeated-measures analysis. Do not enter names or other identifying information into the study.

For final bot/agent trials, select the correct group, Final experiment phase, and assigned difficulty before issuing codes. Use pilot codes for any additional smoke tests. Results defaults to Final experiments only. Choose group, task, exact batch, inclusive UTC start-date range, or latest N matching started trials as needed. Preview lists trial IDs, oldest/newest starts, and outcomes; exports are separate current snapshots. Raw event export includes all recorded events for the selected trials (or one empty event row for a trial without events). Trial summary export contains one row per trial and event counts. An unfinished trial has no completed_at; an incorrect submission has a completion timestamp and success=false. Keep historical trials as development evidence and back them up securely; don't delete them for routine data collection. Export files contain no enrollment codes or admin tokens. Protect participant aliases and raw data, and follow the approved retention and withdrawal procedure.
