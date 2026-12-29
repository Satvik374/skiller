# Harness checklist

Build the harness before touching weights: context assembly, verified edits,
execution and a forced verification pass can roughly double a small model's
success rate with no training at all. Walk this list item by item when
reviewing or building the scaffold around the model. Every unchecked box is
cheaper to fix than a training run.

## Context assembly

- [ ] The file being changed is included verbatim and complete — not
      truncated, not summarized.
- [ ] Signatures (docstrings, no bodies) of everything the target file
      calls, so the model stops inventing APIs.
- [ ] One or two real callers, so usage conventions are visible.
- [ ] Existing tests for the area, when they exist.
- [ ] Little else. Irrelevant context actively hurts small models; audit
      what fraction of the window is the actual task.
- [ ] Retrieval is measured: when the model edits the wrong file, log
      whether the right file was even in context before blaming the model.
- [ ] No auto-generated repository instruction files by default — no
      average gain, about 20% more cost. Hand-written, task-specific
      instructions only.

## Edit format

- [ ] Search/replace with unique anchors. Never line-numbered diffs; they
      are the worst-performing format measured.
- [ ] Every patch is verified to have applied, and the applied result is
      shown back (or diffed) before tests run.
- [ ] A failed anchor match is a harness event, not a model failure: log
      it, and resample rather than asking the model to repair blind.

## Execution and verification

- [ ] The relevant tests actually run after every candidate patch, and the
      full output is read — not just the exit code, not the model's summary
      of it.
- [ ] Never accept "done". The patch applied, the tests ran, the output was
      read: all three, every time. Small models report success on failed
      edits; that is documented behaviour, not a rare bug.
- [ ] Forced exit check against the original request before finishing:
      does the change do what was asked, and only that?
- [ ] Sandbox: bounded time per command, no secrets in the environment, no
      network by default.

## Retries and rounds

- [ ] Independent resampling at temperature as the default retry. Below
      roughly 7B, a fresh attempt beats showing the model its own failed
      attempt, which measurably costs accuracy.
- [ ] When repairing (7B+), pass the concrete failing assertion and require
      that the code change — not "look at your error and try again".
- [ ] Round budget 10–20 interactions; gains flatten around 30–45. A task
      still failing at the cap is a routing decision (cascade/escalate),
      not a reason to loop.
- [ ] Loop detection: identical patch resubmitted, same failing test three
      times, or edits oscillating between two states all trigger resample
      or escalation, never another identical round.

## Decoding and formats

- [ ] Constrain transport (JSON, patch headers, paths), not the solution
      search. Hard schemas convert visible format errors into valid wrong
      answers; track the wrong-but-valid rate.
- [ ] Grammar constraints verified on the actual serving backend, not just
      the one used in development.
- [ ] fp16/int8 serving by default. int4 costs correctness and code
      quality and methods differ; if int4 is used, it is measured per
      method on the private eval (see `eval-protocol.md`).

## Routing

- [ ] A cascade/escalation path exists for tasks the small model cannot
      resolve within budget, with the threshold set from eval data
      (cost per resolved task), not vibes.
- [ ] Escalation carries the work so far (context, failed candidates,
      failing assertions) so the bigger model does not start cold.

## Instrumentation

- [ ] Every run logs: model + checkpoint + quantization, context size,
      rounds used, patch-apply failures, test outcomes, tokens and cost.
      Without this, harness changes cannot be evaluated and regressions
      cannot be attributed.
- [ ] Failure taxonomy reviewed weekly: invented APIs, format breaks,
      loops, wrong file, gamed tests — each maps to a different fix
      (see the triage table in SKILL.md).
