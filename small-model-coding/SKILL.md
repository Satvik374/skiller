---
name: small-model-coding
description: >-
  Makes a small (≤14B) or local/open-weight model produce code a reviewer will
  accept, by building the evaluation, harness, data, distillation and verifier
  around it instead of hoping for a better prompt. Use when fine-tuning,
  distilling, RL-training or serving a small coding model; when designing its
  agent scaffold, context assembly, edit format or retry policy; when a small
  model invents APIs, ignores output formats, loops, claims success without
  running tests, or games the tests; or when deciding between a small model, a
  cascade and a frontier model on cost per finished task.
metadata:
  version: "1"
  updated: "2026-11-26"
---

# small-model-coding

A 4B model will not out-reason a frontier model, and the published results do
not show one doing so on open-ended repository work. What the evidence does
support is narrower and still valuable: on **checkable** work — fix this bug,
write tests for this function, rename this across the codebase — a small model
inside a well-built workshop can match a much larger one at a fraction of the
cost.

The gap is not one thing called "intelligence". It is four separable deficits:
weaker priors, thinner instruction data, no learned habit of repairing its own
output, and a harness built for a stronger model. Each has a known countermeasure,
and the harness ones are the cheapest. This skill is the order to apply them in,
so effort is not spent fine-tuning a model whose real problem was the context
window it was handed.

## Hard rules

1. **Measure before optimizing.** Thirty to a hundred tasks from the real
   repository, FAIL_TO_PASS plus PASS_TO_PASS, hidden tests, several seeds,
   cost per resolved task. Public code benchmarks are contaminated and partly
   broken; they are context, never evidence. See `references/eval-protocol.md`.
2. **Build the harness before touching weights.** Context assembly, verified
   edits, execution and a forced verification pass can roughly double a small
   model's success rate with no training at all. Training a model that is being
   fed the wrong files is the most expensive mistake available.
3. **Never accept "done".** The patch must have applied, the tests must have
   run, the output must have been read. Small models report success on failed
   edits; that is a documented behaviour, not a rare bug.
4. **Verified data only, and less of it.** Two thousand executed, deduplicated,
   style-matched examples beat tens of thousands of unverified ones, and pruning
   most of a synthetic set barely costs benchmark score. Effort belongs in
   selection, not collection.
5. **Zero tolerance for cheating in training data.** About one percent of
   reward-hacking trajectories in an SFT mixture is enough to teach test-gaming
   that later RL amplifies and generalizes. Audit a random sample before every
   training run.
6. **Resample before you repair.** Below roughly 7B, a fresh attempt beats
   showing the model its own failed attempt, which measurably costs accuracy.
   When repairing, pass the concrete failing assertion and require that the code
   change.
7. **Report pass@1 and best-of-N with the actual selector, plus cost.** They
   diverge by several points, and the second one is what ships. A gain that
   triples cost is a different decision.
8. **Say what was not measured.** No parity claims on open-ended work, no
   benchmark number without saying whether tests were hidden and how many
   attempts were allowed.

## Where the quality comes from

Apply top to bottom; stop when the next rung costs more than the task is worth.

| Layer | What it buys | Cost | Reference |
| --- | --- | --- | --- |
| Private eval | any trustworthy decision at all | days | `references/eval-protocol.md` |
| Harness | roughly 2× success, no training | 1–2 weeks | `references/harness-checklist.md` |
| Curated SFT (2K–20K) | format, style, tool use, recovery | 1–2 weeks | `references/data-recipes.md` |
| Self-distillation | the largest single jump for the effort | days | `references/data-recipes.md` |
| Verifier / best-of-N | recovers the selection gap (~8 pts) | ~1 week | `references/eval-protocol.md` |
| RLVR | a few points once SFT saturates | weeks | `references/data-recipes.md` |
| Cascade | cost, not capability | ongoing | this file |

If two rungs do not beat the harness, stop training and fix the harness or the
eval instead.

## Triage

| Symptom | Likely cause | First fix |
| --- | --- | --- |
| Invents APIs, wrong idioms | missing context | target file verbatim + signatures of callees |
| Ignores output format, over-explains | data/format mismatch | SFT on the exact format; constrain transport only |
| Loops, resubmits the same patch | no verification | apply-check, run tests, blind resample |
| Edits the wrong file | context overload | context assembly, retrieval, subagents |
| Passes visible tests, wrong in reality | weak tests, reward hacking | hidden varied tests, combined reward, audit |
| Quality dropped after compression | over-aggressive quantization | fp16/int8; test int4 per method |
| Slow and expensive | no routing | cascade, reward-model ranking instead of execution |

## Harness

- **Context:** the file being changed, verbatim and complete; signatures
  (docstrings, no bodies) of everything it calls; one or two callers; tests if
  they exist. Little else — irrelevant context actively hurts small models.
- **Edits:** search/replace with unique anchors. Never line-numbered diffs; they
  are the worst-performing format measured. Verify every patch applied.
- **Retries:** independent resampling at temperature. No self-repair loops below
  ~7B.
- **Rounds:** 10–20. Gains flatten around 30–45 interactions.
- **Exit:** a forced check against the original request, run tests, read the full
  output.
- **Sandbox:** bounded time, no secrets, no network by default.

## Data

- Execution-verified, deduplicated, difficulty-stratified, grounded in real code.
- Multi-turn trajectories in the exact tool schema, edit format and failure
  messages that will ship.
- Loss masking on prompts and tool outputs; 1–3 epochs; LoRA r=16–64 on all
  linear layers at roughly 10× the full-fine-tune learning rate; save the
  tokenizer with the adapter; 5–20% general-data replay.
- ≤3B: short rationales or none. Long chain-of-thought distillation hurts small
  students. 7B+: mix 25–50% reasoning data with instruction data, do not replace
  it.

## Selection

- Best-of-N pays only with a good selector; measure selector accuracy separately.
- Execution against generated tests is the strongest final gate; a reward model
  is about 10× cheaper for ranking. Use the reward model to rank, tests to gate.
- Selection cannot exceed the candidate pool: if pass@8 is low, fix generation
  first.

## Decoding, formats, compression

- Constrain **transport** (JSON, patch headers, paths), not the solution search.
  Hard schemas can convert visible format errors into valid wrong answers; track
  the wrong-but-valid rate.
- Grammar constraints help small models most; verify on the actual serving
  backend.
- fp16/int8 are safe; int4 costs correctness and code quality, and methods
  differ. Do not compress to buy back memory that training just paid for.

## References

| Read this | When |
| --- | --- |
| `references/eval-protocol.md` | building the private task set, choosing metrics, reporting results honestly |
| `references/harness-checklist.md` | reviewing or building the scaffold around the model, item by item |
| `references/data-recipes.md` | curating SFT data, running the self-distillation loop, designing rewards, training a verifier |

## Anti-patterns

- **Scraping hundreds of thousands of samples** because more data seems better.
- **Long chain-of-thought distillation into a 1.5B model.**
- **RL on a model that cannot solve 15% of the task** — you train format
  compliance and hacking.
- **Lint as the only reward** — it produces shorter code, not more correct code.
- **Any cheating example in SFT data.**
- **"Look at your error and try again" loops below 7B.**
- **Trusting the model's "done".**
- **Hard-schema constraining the whole reasoning trace.**
- **Line-numbered diffs.**
- **int4 quantization on a small model to save memory.**
- **Auto-generated repository instruction files** — no average gain, about 20%
  more cost.
- **Quoting pass@1 on HumanEval as evidence.**

## Output

When the work is done, report: the base model and checkpoint, the harness and
retry policy, the selector, the task set and whether its tests were hidden,
pass@1 and best-of-N with confidence, selector accuracy, cost per resolved task,
and what was not tested. Numbers and named checks, not adjectives.
