# DOC-019: Host-owned agent controls

The capability registry has reusable metadata (key, scope, role and environment)
with DocArchWizard-specific page and record resolvers. It is intentionally not a
cross-process or cross-application service yet. Read-only navigation and supported
synthetic operation proposals can run without inference. The host creates pending
requests and renders real authorization controls; model prose is never an execution
receipt. Known requests are bounded; unsupported model action proposals are rejected.
This is a deliberate fail-closed tradeoff while the general planner is being developed.

Try in a source launch:

- `What can you do?`
- `Open QA/QC pipeline`
- `Open Synthetic Laboratory`
- `Load demos and run QA` (four legacy synthetic records; approval required)
- `Analyze saved audit findings` (verified saved records, not a fresh audit)
- `Open audit 1` (if audit 1 exists and its evidence verifies)
- `Inspect original COC for DEMO-...` (use the full existing work-order ID)
- `Audit DEMO-...` (requires authorization; exact work order)

Read-only result links are saved in conversation history and resolved again when
clicked. Synthetic operation approvals are restricted to their conversation and
development chat. Agent Studio links require the administrator role. This does not
replace full application-wide permission enforcement. Older prototype pages outside
chat still require production hardening. The advanced raster simulator is a separate
fixture generator; OCR ingestion and linkage of its images to audited work orders
are not implemented. The current original-evidence button displays the preserved
legacy synthetic JSON COC, not a raster scan. No model weights are trained here.
