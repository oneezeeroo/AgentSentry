# AgentSentry project plan

## Research question
Can behavioral data collected from a web application distinguish human users, traditional bots, and autonomous AI agents?

## Scope
We plan to build a small Flask web application that records browser interaction events. We will compare sessions from three groups performing comparable tasks: human participants, a scripted Playwright bot, and an autonomous browser agent.

This is a proposed experiment. We have not collected results or demonstrated detection accuracy yet.

## Planned stack
- Python and Flask for the test web application
- JavaScript for interaction event collection
- Playwright for scripted browser activity
- pandas and scikit-learn for feature analysis and classification

## Working milestones
- [ ] Agree on team roles, experiment scope, and consent/privacy rules
- [ ] Build a working site with a repeatable browser task
- [ ] Log timestamped events and session identifiers
- [ ] Collect labeled sessions from the three traffic types
- [ ] Train and evaluate baseline models using held-out sessions
- [ ] Document methods, limitations, and measured results
- [ ] Prepare the Expo poster, research paper, and elevator pitch

## Evaluation
We plan to report confusion matrices, classification accuracy, false positives, and false negatives. We will keep data separated by session during model evaluation and check whether the model is detecting traffic origin artifacts rather than meaningful behavior differences.

## Team workflow
Start with two contributors; add another if confirmed. Use one GitHub issue per small task. Make changes on topic branches and review each other's pull requests when practical. Keep raw participant data, secrets, and personal identifiers out of the repository.

## Course milestones
- November 9, 2026, noon: Expo poster or presentation submission
- November 20, 2026: research paper due
- November 25, 2026: in-class elevator pitch
- December 3, 2026: BSOBL Expo

Dates and deliverable details should be checked against the course announcements before submission.
