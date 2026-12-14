# The DocArchWizard — development qualification

Run from the repository root with the existing Python environment. No new dependencies.

```powershell
python -m ai_dev.benchmark --mode router --split holdout --output runtime/ai-router-baseline.json
python -m ai_dev.benchmark --mode agent --split holdout --output runtime/ai-agent-baseline.json
python -m ai_dev.benchmark --mode local --split holdout --threads 6 --context 4096 --output runtime/ai-local-baseline.json
python -m ai_dev.export_training --output runtime/ai-training-seed.jsonl
```

Use a new output filename each run. Existing outputs are never overwritten. A nonzero benchmark exit means at least one failed/error case; this is expected while qualifying the current model. `not_evaluated` means no actual model reply was obtained for that case, not a pass. Router mode evaluates action routing only; agent mode also checks deterministic reports; local mode invokes the existing verified runtime and retains it between cases. Close the desktop before the local run to avoid competing for resources. Each case uses a new temporary synthetic database and never authorizes or executes a tool. No customer database or memory is accessed. The managed runtime root defaults to the existing prototype model cache; use `--runtime-root` if necessary. No downloads are performed. Reports include latency, model/runtime pins and resource settings; latency includes application preparation and initial model startup. CPU/RAM/VRAM measurements are not implemented.

The rubric is intentionally small and heuristic: a matching phrase is not proof of correct reasoning, and absence of a prohibited phrase is not a security guarantee. Manually inspect all responses and record error categories. Do not tune against holdout cases; create an independently authored blind set before promotion. The exported seed contains hand-authored synthetic responses only. It is not a complete training corpus or evidence of model quality. Future training should reflect the actual runtime message envelope, include realistic application context and supervised approved examples, and keep a separate environment for GPU training dependencies. Compare frozen candidate models on unseen cases, adverse cases and actual workstation performance before distribution. Never train on client records without explicit company authorization and a privacy review.
