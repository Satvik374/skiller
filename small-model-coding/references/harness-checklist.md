# Harness checklist for small coding models

Work top to bottom. Each item is independently verifiable; none require training.

## 1. Workspace summary

- [ ] Repo root, language/toolchain, install + check commands in one short file the agent always sees.
- [ ] Only what the model cannot infer from code: run commands, layout map, non-obvious constraints. Pointers, not copies.
- [ ] Line budget enforced (e.g. CI check). Auto-generated instruction files did not improve resolution in a controlled study and added ~20% cost.

## 2. Context assembly (per task)

- [ ] Target file included verbatim and complete; partial files cause redeclaration of existing symbols.
- [ ] Signatures (with docstrings, without bodies) of every callee in the plan.
- [ ] One or two callers, so intended usage is visible.
- [ ] Tests for the touched area, if they exist.
- [ ] Nothing else. Budget the context; small models cannot ignore distractors the way large ones can.
- [ ] Retrieval is keyword and symbol based first; add embeddings only if keyword search demonstrably misses.

## 3. Editing

- [ ] Search/replace with unique anchors (enough surrounding lines to be unique).
- [ ] No line numbers, no bare unified diffs — the worst-performing formats.
- [ ] Full-file rewrite allowed only when the file is small or the change is pervasive.
- [ ] Apply-check after every edit: does the anchor match exactly once, did the file change, does it still parse?

## 4. Execution loop

- [ ] Sandbox with bounded timeout, no secrets, no network by default.
- [ ] Fast targeted test command available (single file or test), not only the full suite.
- [ ] Failure output truncated to the first actionable error, with expected vs actual values.
- [ ] Rounds capped at 10–20. Beyond ~30–45 the curve is flat and cost is linear.

## 5. Retry policy

- [ ] Default: independent resampling at temperature, N candidates.
- [ ] No self-repair loops below ~7B; conditioning on the model's own failed attempt costs accuracy.
- [ ] If repairing: include the concrete failing assertion, an explicit "the returned code must change", and re-run tests.
- [ ] Discard candidates that fail to apply or fail to parse before ranking.

## 6. Verification before exit

- [ ] A forced check against the original request, not against the model's own plan.
- [ ] Tests run, output read in full, result quoted.
- [ ] Diff reviewed for unrelated changes.
- [ ] The word "done" is never accepted without one of the above.

## 7. Selection and escalation

- [ ] Best-of-N candidates ranked by a selector (unit tests over reward model) before a human sees them.
- [ ] Escalation to a larger model on timeout, repeated apply failure, or low selector confidence.
- [ ] Per-task cost recorded: tokens, wall-clock, attempts.

## 8. Telemetry worth keeping

- [ ] Per task: resolved, attempts, rounds, tokens, escalation, selector score.
- [ ] Per failure class: bad context, bad edit, bad plan, test-gaming, environment error.
- [ ] Sample of failures reviewed weekly; the distribution says which rung of the ladder to climb next.
