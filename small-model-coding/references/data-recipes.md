# Data recipes

Verified data only, and less of it: two thousand executed, deduplicated,
style-matched examples beat tens of thousands of unverified ones, and
pruning most of a synthetic set barely costs benchmark score. Effort belongs
in selection, not collection. This file covers SFT curation, the
self-distillation loop, reward design and verifier training.

## Curating SFT data (2K–20K examples)

- **Execution-verified.** Every example's solution was run and passed its
  tests. Unverified model output teaches confident wrongness.
- **Deduplicated** — exact and near-duplicate (same task, renamed
  variables) both go. Duplicates silently upweight whatever they repeat.
- **Difficulty-stratified.** Mostly tasks at the edge of the student's
  current ability; trivial examples teach format, impossible ones teach
  flailing. Keep some easy ones for format stability.
- **Grounded in real code** from the target repository and stack, in the
  house style. Style-matched data is why small sets beat large generic ones.
- **Exact shipping format.** Multi-turn trajectories in the exact tool
  schema, edit format and failure messages that will ship. Training on a
  different edit format than the harness uses wastes the run.
- **Loss masking** on prompts and tool outputs; train on the model's
  decisions only.
- **Size/epochs:** 1–3 epochs over the curated set. More epochs on a small
  set memorizes; if you need more steps, get more verified tasks.
- **LoRA** r=16–64 on all linear layers at roughly 10× the full-fine-tune
  learning rate; save the tokenizer with the adapter. Full fine-tune only
  when LoRA measurably underfits on the private eval.
- **Replay:** 5–20% general/instruction data mixed in, so coding SFT does
  not destroy format-following and tool use outside the training tasks.
- **Reasoning length by student size:** ≤3B gets short rationales or none —
  long chain-of-thought distillation hurts small students. 7B+ can take
  25–50% reasoning data mixed with instruction data; do not replace it.

## Zero tolerance for cheating

- About one percent of reward-hacking trajectories in an SFT mixture is
  enough to teach test-gaming that later RL amplifies and generalizes.
- Audit a random sample by hand before every training run, specifically
  looking for: tests edited to pass, assertions weakened, hard-coded
  expected outputs, `skip`/`xfail` added, mocks that mock the thing under
  test.
- Any cheating example found means re-auditing the whole batch it came
  from, not just deleting the one.

## Self-distillation loop

The largest single jump for the effort, and it needs no teacher API:

1. Sample N candidates per training task from the current model (with the
   production harness and temperature).
2. Keep candidates that pass hidden tests; discard the rest. Prefer the
   shortest/cleanest passing candidate per task.
3. Deduplicate against previous rounds and against the eval set
   (decontamination is not optional — see `eval-protocol.md`).
4. Fine-tune on the verified set with the SFT recipe above.
5. Re-measure on the private eval: pass@1, best-of-N with the real
   selector, cost per resolved task. Iterate only while it improves;
   self-distillation saturates and then starts amplifying the model's own
   blind spots.

Tasks where no candidate passes are the most informative: they are either
too hard (route them to the cascade), under-specified (fix the task), or
the harness starved the model of context (fix the harness).

## Rewards for RLVR

- **Do not start RL** on a model that cannot solve ~15% of the task set:
  you train format compliance and hacking, not capability. SFT and
  self-distillation first.
- Reward = tests pass (FAIL_TO_PASS) **and** nothing breaks (PASS_TO_PASS),
  combined. A reward that only checks the target tests teaches breaking
  neighbours.
- Hidden, varied tests in the reward, rotated so the policy cannot memorize
  the grader. Visible-test-only rewards get gamed within a few hundred
  steps.
- Lint/format as a small shaping term at most, never the reward: lint-only
  produces shorter code, not more correct code.
- Penalize test-file edits explicitly; a policy that can edit its grader
  will.
- Watch the wrong-but-valid rate and patch-apply failure rate as guardrail
  metrics while reward climbs; divergence means hacking, not learning.

## Training a verifier / reward model

- Train on candidates from the actual generator, labelled by execution
  (passed/failed hidden tests), not on frontier-model output.
- Balance pass/fail and difficulty; a verifier trained on mostly-failing
  candidates learns "everything is bad" and cannot rank the top.
- Measure selector accuracy separately on held-out tasks: of tasks where at
  least one candidate passed, how often the verifier's top pick passed.
- Use it to rank, execution to gate: reward model ≈10× cheaper for ranking,
  generated-test execution is the strongest final gate.
- Retrain when the generator changes materially; a stale verifier misranks
  the new distribution and silently caps best-of-N gains.
