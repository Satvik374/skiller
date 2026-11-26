# Eval protocol for small coding models

## Why private evals

Public code benchmarks are contaminated (answers circulated online) and partly broken (over-strict tests, underspecified prompts, low-coverage tests). One major lab stopped using the most cited one; roughly 30% of tasks in another are estimated broken. Public scores are for context, never for decisions.

## Minimum viable eval

1. **30–100 tasks** drawn from the real repository and workflow. Record task IDs, dataset version, split.
2. **Two checks per task:**
   - FAIL_TO_PASS — the specific bug or feature is genuinely fixed.
   - PASS_TO_PASS — nothing else broke.
   Tests hidden from the agent.
3. **Multiple seeds** per task. Report variance, not a single run; seed parameters are not always honoured by serving stacks.
4. **Metrics:**
   - pass@1 (generation capability)
   - best-of-N with the real selector (shipped capability)
   - selector accuracy, measured separately
   - tokens and wall-clock per resolved task
   - escalation rate
5. **Contamination check:** n-gram overlap between training data and every reported benchmark.
6. **Human spot-check** of ~10 successes and ~10 failures. Automated tests miss wrong-but-passing code.

## Task selection

- Mix: single-function synthesis, bug fix in context, multi-file edit, test writing, refactor with behaviour preserved.
- Include at least 20% of tasks that require finding a file the model was not given.
- Prefer tasks where a wrong answer is detectable; discard tasks with ambiguous acceptance criteria.

## Reading results honestly

- A 3-point gain that triples cost is a different decision — always show the cost column.
- Compare within your own harness; cross-paper numbers vary by protocol.
- Best-of-N without selector accuracy is a vanity metric.
- If pass@k is high and best@k is low, the bottleneck is selection, not generation.
- If both are low, the bottleneck is context and data, not decoding.

## Reporting template

```
Model:            <base + adapter/checkpoint>
Harness:          <scaffold, rounds, retry policy>
Selector:         <none | tests | reward model | LLM judge>
Tasks:            <n>, <source>, <date>, contamination-checked: yes/no
pass@1:           <%>  (95% CI)
best@N (N=..):    <%>
Selector acc.:    <%>
Cost/resolved:    <tokens, seconds, attempts>
Known gaps:       <what was not tested>
```

Never report a benchmark number without saying whether the tests were hidden, how many attempts were allowed, and which selector picked the winner.
