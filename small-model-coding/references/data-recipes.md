# Data recipes

## SFT set (2K–20K samples beats 100K+ generic ones)

Each sample:

- **Task** grounded in real code (a real function, docstring or issue, not an invented prompt).
- **Trajectory** in the exact tool schema, edit format and message style shipped, including failure and recovery turns.
- **Verification:** the final code was executed and passed; record the test command and result.
- **Metadata:** language, difficulty, source, dedup cluster id, contamination-check result.

Construction loop:

1. Harvest seeds from the repository (functions, issues, pull requests, test failures).
2. Synthesize instructions from seeds with a strong model.
3. Generate solutions with the strongest model available; keep only execution-verified ones.
4. Deduplicate by embedding or AST cluster; drop clusters where one near-duplicate dominates.
5. Stratify by difficulty; oversample hard-but-solvable.
6. Contaminate-check against every benchmark that will be reported.
7. Manually audit a random 100 for cheating patterns (hardcoded outputs, test special-casing) — discard the batch if any appear.

Training:

- Mask prompts and tool outputs from the loss.
- 1–3 epochs; monitor a held-out task metric, not training loss.
- LoRA r=16–64 on all linear layers, learning rate about 10× full fine-tune.
- 5–20% general-data replay to limit forgetting.
- Save the tokenizer with the adapter; mismatched chat templates silently ruin results.

## Self-distillation loop

```
for iteration in 1..2:
    samples = model.generate(seed_tasks, temperature=tuned, truncation=tuned, n=K)
    keep = [s for s in samples if executes(s) and passes_tests(s)]
    keep = cluster_and_diversify(keep)          # selection is where the gain is
    keep += high_quality_reference_examples     # anchor style and format
    model = sft(model, keep, epochs=1..3, mask_tool_outputs=True)
```

Rules:

- Filter by execution, never by the model's own confidence.
- Keep diversity; a set of near-identical solutions teaches verbatim recall.
- ≤3B: concise rationales or none. Long chain-of-thought supervision hurts small students.
- 7B+: mix 25–50% reasoning-bearing samples with plain instruction data; do not replace it.
- Evaluate on the private task set after each iteration; stop when it stops moving.

## RLVR reward design

- Execution reward: fraction of tests passed (dense), plus a binary all-pass term.
- Static analysis as a small auxiliary term only; lint-only rewards shorten code without improving correctness.
- Test synthesis: derive tests from near-correct faulty programs to catch latent logic errors; filter invalid or redundant tests.
- Audit for hacking every checkpoint: hardcoded outputs, special-cased inputs, deleted or skipped tests, comment tricks, shortened code to dodge style checks.
- Stop if pass@1 was near zero before RL — go back to SFT.

## Verifier training

- Task: given problem and candidate, predict pass/fail with a short diagnostic.
- For small verifiers, on-policy rollouts matter most; keep negatives (failed candidates) in the mix.
- Train against execution ground truth, not model judgement.
- Evaluate as a selector: accuracy at picking the correct candidate from N, not classification accuracy alone.
