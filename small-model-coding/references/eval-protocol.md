# Private eval protocol

The eval is the first thing to build and the thing every later decision
(harness change, SFT mixture, verifier, cascade threshold) is measured
against. Public code benchmarks are contaminated and partly broken; they are
context, never evidence. This file is how to build a task set you can trust
and report results from it honestly.

## Building the task set

- **30–100 tasks from the real repository.** Sample from actual history:
  merged bug-fix PRs, reverted commits, issues with a known-good fix. Tasks
  invented by a model measure the model's imagination, not your workload.
- Each task is a triple: the repo state before the fix, the request as it
  was actually phrased, and the tests that prove the fix.
- **FAIL_TO_PASS + PASS_TO_PASS.** FAIL_TO_PASS tests fail before the fix and
  pass after; PASS_TO_PASS tests passed before and must still pass. A patch
  that fixes the target and breaks three neighbours is not a resolution.
- **Hidden tests.** The model never sees the grading tests. Visible tests
  get gamed — by training data, by best-of-N selection, and by the model
  pattern-matching the assertion instead of fixing the bug. Keep at least
  one varied/hidden variant per task (different inputs, same behaviour).
- **Freeze it.** Version the task set. When you add tasks, bump the version
  and re-baseline; never compare numbers across task-set versions.
- **Decontaminate against training data.** Any task whose fix, tests or
  near-duplicate appears in SFT/distillation data is burned. Check by
  searching the training corpus for the task's test names and distinctive
  strings before every training run.
- Stratify by difficulty and type (bug fix, feature, refactor, test
  writing) so a change that helps easy tasks and hurts hard ones is visible.

## Running it

- **Several seeds.** Small models have high variance; a single run at
  temperature > 0 is an anecdote. Report the mean and the spread.
- **Fixed budget.** Same rounds, same context assembly, same retry policy
  for every candidate. A gain bought with 3× the attempts is a cost
  decision, not a capability gain — say which it is.
- **pass@1 and best-of-N with the actual selector.** They diverge by
  several points. Report both, plus selector accuracy measured separately:
  of the tasks where at least one candidate passed, how often did the
  selector pick a passing one?
- **Cost per resolved task**, not cost per token: tokens × price + tool/
  execution time, divided by resolutions. This is the number that decides
  small-vs-cascade-vs-frontier.
- Record the full configuration with every result: base model and
  checkpoint, quantization, harness version, edit format, temperature,
  rounds, selector. A number without its configuration cannot be reproduced
  or compared.

## Choosing metrics

- Primary: resolved rate (FAIL_TO_PASS green, PASS_TO_PASS intact).
- Guardrails: wrong-but-valid rate under constrained decoding, patch-apply
  failure rate, test-gaming incidents found in audit, latency per task.
- Never a single proxy: lint-only or format-only rewards produce shorter,
  cleaner, wronger code.

## Reporting honestly

- State whether tests were hidden, how many attempts were allowed, and how
  many seeds were run — next to every number, not in a footnote.
- No parity claims on open-ended work from checkable-task results.
- Say what was not measured: task types absent from the set, repos not
  covered, failure modes the set cannot see.
- When a change does not beat the previous rung, report that too. "Two
  rungs did not beat the harness, so we stopped training" is a result.

## Verifier / best-of-N notes

- Execution against generated tests is the strongest final gate; a reward
  model is roughly 10× cheaper and belongs in ranking, not gating. Rank
  with the reward model, gate with tests.
- Selection cannot exceed the candidate pool: if pass@8 is low, fix
  generation (context, data, decoding) before buying a better selector.
- Measure the selector on held-out candidates from the same generator it
  will rank in production; a selector tuned on frontier-model candidates
  misranks small-model ones.
