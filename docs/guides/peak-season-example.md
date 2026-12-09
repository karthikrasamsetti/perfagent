# From a performance question to a decision

A useful test starts with the decision someone needs to make. For a seasonal checkout, the question might be “Can checkout handle 2.5 times last year's measured peak while returning successful orders?” The prior peak, traffic multiplier, response checks and latency limit come from the tester.

## Run the peak-season example

1. In **Describe** (Manual form tab), enter the target and checkout request. State what success means. Under the request, set the exact expected HTTP status and required JSON field when known. Exact checks work with the rules planner. Natural-language expectations guide the AI draft and should be confirmed in Review.
2. Select **Requests per second**. Open **Calculate from a previous peak**, enter 50 and 2.5, then use the calculated target of 125 req/s. Keep the ramp enabled. For a 60-second test the stages are 12 seconds up, 36 seconds steady, and 12 seconds down. Set a latency budget if one applies.
3. In **Review**, confirm the requests, checks, target and stages. The HTTP rate applies across the ordered journey. A single endpoint gets the full target. A journey with two requests per iteration schedules half as many journey starts.
4. In **Verify**, select **Check everything**. Setup, syntax and each journey (sent once) send no load; the optional smoke test sends a short run. Confirm the selected script and execution location, and launch only against an approved target. If Review warns that the test is too short for a rate target, lengthen it first.
5. In **Report**, read the steady-state delivery result alongside the k6 thresholds and HTTP outcomes. A passing average of 125 req/s over 36 seconds requires at least 4,500 completed request attempts during the hold. Failed responses count toward traffic delivery and are judged separately. Zero dropped iterations is a separate k6 rule. A hold average does not prove that every second met the target. HTTP status percentages use all requests as the denominator. Artifacts without request status evidence cannot supply that breakdown.

The **Threshold results** table shows breached rules first and displays check pass rates as percentages. For a completed ramped HTTP workload, the traffic caption identifies the hold as the measurement interval in both the screen and the HTML export.

## Implementation tracker

| SNO | Feature | Remarks and acceptance |
| --- | --- | --- |
| 1 | Peak-season workload | Implemented for one ordered journey. Describe calculates the target and proposes ramp, hold and ramp-down. Verify the 50 × 2.5 example above. |
| 2 | Independent endpoint targets | Implemented in Review and k6 generation for local or exported tests. Choose an HTTP-rate workload, add a journey for each independent flow, and set its HTTP requests/s under Journey settings. For example, assign 95 to a one-step browse journey and 30 to a three-step checkout. The latter schedules 10 complete checkouts/s. Each journey has its own count threshold. Managed admission still requires one constant-rate journey. Live multi-journey release acceptance is pending. |
| 3 | Approval summary | Implemented for numeric budgets and configured response checks. Review shows each rule and its scope. Test free-text business expectations separately before claiming full coverage. |
| 4 | Dynamic data preview | Implemented for sample previews. Review two iterations before sending traffic. Runtime captures still require verification against the target. |
| 5 | Requirement evidence | Implemented for frozen numeric budgets on generated full runs. Review and Report share rule identities. Partial runs require an insufficient-evidence outcome. |
| 6 | Steady-state consistency | Implemented for overall traffic in new ramped HTTP scripts. In Report → Traffic delivery, open **Inspect steady-state windows** to see the average request rate in each interval. Expand **Traffic delivery by journey** for tests with individual journey targets. New CI framework exports collect these windows. Hosted CI acceptance remains open. |
| 7 | Failure investigation | Partial. Report and HTML group status failures and failed checks by endpoint, with check completion phases for new local ramped HTTP runs. New exports retain CI check phases and structured HTTP failure examples. Expand **View example** for one observed request duration. Use Inspect log line to open a matching retained generated failure entry. Hosted acceptance remains open. |
| 8 | Report-first onboarding | Partial. Project workspace accepts an existing k6 summary for a saved test. Add standalone import for clients bringing only a result file. |
| 9 | Follow-up experiments | Open. Suggest one changed variable from a finding, show the diff and require approval before execution. |
| 10 | Migration and evidence-led discovery | Partial. Supported imports feed drafting. Add a coverage comparison showing preserved, changed and unsupported behavior before migration approval. |
| 11 | Browser and hybrid workloads | Future milestone. Verify browser journeys and Web Vitals under separately budgeted browser and API load. |
| 12 | Release acceptance | Open. Exercise the workflow in a browser and compare local, CI, HTML and UI outcomes on the same known fixtures, including failed checks, interrupted runs and missing telemetry. |
