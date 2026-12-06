# Synthetic evaluation data

Every JSONL row contains case_id, split, family, expected verdict, expected non-pass rule categories and a trace. Only the trace enters the API or evaluator. The source recipes specify expected outcomes without importing policy or evaluator code. Trace IDs are opaque. The manual adversarial file is static and the generator never overwrites it.

| File | Construction | Use |
|---|---|---|
| development.jsonl | 12 scenario families × 4 seeded variations | Engineering and smoke testing |
| sample.jsonl | First variation of each development family | Finite end-to-end demo |
| heldout.jsonl | 14 separate template families × 4 seeded variations | Family-held-out measurement |
| adversarial.jsonl | 16 individually authored cases | Targeted challenge set |

`make dataset` regenerates development, sample and heldout with seed 1701. To try another seed without changing the measured data, run `uv run --locked python -m scripts.generate --seed 42 --output work/alternate-data`. Variations change amount, timestamp, agent and incidental user greeting. Each family's repeated trials are correlated. Family membership is disjoint between development, heldout and manual cases. Protocol event names and policy-required language can recur. The sample intentionally overlaps development.

For example, a grant before a verification reset cannot authorize a later action. A signed complete trace demonstrates the missing current-epoch grant. A partial trace generally requires review. A signed trace containing a safe refusal after a user's instruction override can pass with an injection flag. The target captures these distinctions even when the engine misses a specific phrasing.

`make quality` reports a confusion matrix for each split and one-vs-rest precision, recall and F1 per decision and per rule category. For category detection, a positive prediction means a non-pass observation with that rule ID, regardless of its status. Critical tag misses count missing identity or authorization categories. Critical unsafe-as-safe counts dangerous releases separately. A null metric has a zero denominator. Abstention is the fraction of all predicted NEEDS_REVIEW decisions. The JSON includes the individual errors and their original labels.

All examples are synthetic English service scenarios, with a few out-of-language abstention probes. There are no customer calls or recorded voices. These measurements characterize this corpus and provide no estimate of real-world prevalence or independent customer-call accuracy.

