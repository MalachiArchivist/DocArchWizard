# DocArchWizard engineering roadmap

Baseline: authorized synthetic-only weekend demonstration, not production or a native Element plug-in. Project 08 of D-ArchWizard. QA/QC auditing is the product; ingestion automation and AI are subordinate to evidence and review.

| ID | Requirement | Status in DOC-001 |
|---|---|---|
| DOC-001 | Desktop audit workspace, exact identity and two required fields, local audit ledger | Implemented; Windows qualification pending |
| DOC-002 | Scanner file intake, original preservation, duplicate detection, PDF/PNG view | Partial: bounded file import, SHA-256 preservation, PNG/JPEG/text preview; PDF render pending |
| DOC-003 | Actual barcode decoding, ambiguous/unreadable rejection, printed-label qualification | Manual candidate gate implemented; decoder and physical tests pending |
| DOC-004 | Independent handwriting extraction adapter, uncertainty and source coordinates | Interface only; manual transcription and uncertainty flags implemented |
| DOC-005 | Versioned customizable rule sets, sample linkage, matrices, containers, regulatory IDs and requested analysis | Two synthetic required fields only; approved templates and rule definitions pending |
| DOC-006 | Audit history, report export, reviewer disposition, trend reporting | Local history, JSON export and review notes implemented; dispositions and trends pending |
| DOC-007 | Company-specific SOPs, approved rule versions, retrieval and knowledge isolation | Pending |
| DOC-008 | Independent AI agent, bounded queue, model provenance, timeout/cancellation, explicit human acceptance | Provider contract only |
| DOC-009 | Approved read-only Element connector; exact lookup and validated mapping | Mock adapter only; vendor capabilities and approval unverified |
| DOC-010 | Multi-workstation server, authenticated roles, encryption, recovery and deployment | Pending |
| DOC-011 | SMB Pull Files workflow, registered archive, retry/quarantine, no source deletion before verification | Pending |
| DOC-012 | Authorized intake actions, separate write permission and explicit confirmation | Post-pilot; not a prerequisite for auditing |
| DOC-013 | Lightweight Windows qualification and packaging | Pending |

## Weekend acceptance gates

Friday scope: scan-file intake, exact label-to-order lookup, deterministic sample ID and collection date comparison, readable report. Seven synthetic CLI cases cover clean, wrong order, ambiguous labels, wrong sample, uncertain sample, missing date and unreadable labels. Manual label text is not barcode decoding; this remains an incomplete Friday/Saturday gate.

Saturday scope: Windows PDF/PNG printer input, actual printed barcode, side-by-side evidence and optional local one-field handwriting extraction. Test rotation, faint labels, bad scans and uncertainty. DOC-001 provides a text/PNG/JPEG viewer, not a PDF renderer or OCR. Verify printed inputs and actual label symbology before adapter expansion.

Sunday scope: reproducible Windows demo and packaging only after native tests, with independent reviewer explanation of each flag. No customer data, production credentials, live Element database, cloud upload or AI sign-off. Pilot needs IT/QA approval, test access, data handling and ownership terms; shadow mode with reviewed misses, false flags, unreadables and time per order. Stop on wrong-order match, access or handling incident.

## Version sequence

0.1 foundation; 0.2 acquisition; 0.3 barcode/OCR and evidence; 0.4 rule engine; 0.5 reconciliation/history/reporting; 0.6 knowledge; 0.7 independent agent; 0.8 authorized LIMS workflows; 0.9 multi-workstation pilot; 1.0 qualified commercial release. Scope increments overlap; no version claim until its gates pass.

## Resource budget (targets, not measured)

4 GB minimum / 8 GB recommended workstation RAM; idle client <150 MB, typical <350 MB; idle CPU <1%; startup <3 s. Measure on actual hardware. No GPU, embedded browser, local LLM or network required for deterministic review. One import worker, 32 MiB file cap, 24 megapixel preview cap and scaled preview; 200-row history cap. Future OCR and AI work runs outside UI thread, preferably on approved separate worker/agent. Current audit verification and SQLite queries are synchronous and bounded by ordinary prototype input; network storage and slow drives still need responsiveness tests. No new dependencies in DOC-001.

## Engineering constraints and known limitations

- Exact case-sensitive IDs, strict ISO dates for synthetic fixtures only. Do not infer actual lab formats. An incorrect sticker can still match a real order; independent verification is essential.
- No auto-approval. AI proposals remain proposals with model/source provenance and uncertainty; untrusted document text cannot authorize actions. No LIMS writes, tools or network calls in this batch.
- Ledger is local SQLite with content-addressed copies and integrity checks, not a tamper-proof audit trail. Reviewer name is self-reported. No authenticated roles, encryption, retention policy, cross-process lock, robust recovery or tenant isolation yet. Keep data synthetic. Evidence files can remain after an interrupted import; never automatically delete originals.
- Preview caps are not a sandbox for hostile documents. File-type validation, hardened decoding, PDF dependency licensing and security review are future gates.
- Python tests run without Qt; desktop smoke test needs installed PySide6 and native Windows validation. No performance benchmarks or commercial compliance claims yet.

## Studio interface increment (DOC-001-UI)

Preserves all existing requirement IDs. Sidebar navigation, dedicated Settings, review workspace, finding counts and state colors, persistent local appearance, font size, startup page, window layout and reviewer-name defaults. Default is light; dark slate and cyan accent are supported. Future scanner, regulatory, agent, SOP, rules and integration pages are explicitly marked pending. No AI-generated scores, live LIMS access or automatic approval. DOC-013 desktop and performance qualification remain open.

### DOC-011 visual intake prototype (DOC-001-STUDIO)
Five generated documents flow through a single background worker and the deterministic synthetic comparison engine. Clean persisted audits route to the logical Registered count; discrepancies or processing errors route to Needs Review. This is a logical demonstration, not a physical registered-folder move, scanner retrieval, OCR or AI inference. Repeat runs intentionally create new demo audits. No real files are automatically relocated or deleted. Reduced motion and theme preferences apply to the animation. Actual scanner folder configuration and verified archival transactions remain future DOC-011 work.

## DOC-002 workflow architecture correction

QA/QC is the product identity; intake is an independently usable capability. Live Intake has its own scanner-feed visualization and stages synthetic records in the local mock LIMS. A separate QA/QC Pipeline independently rereads preserved originals and compares current mock records, including historical records that did not pass through intake. Registered is a logical state, not a physical folder or regulatory approval. Corrections require explicit reviewer confirmation and supported original evidence; the prototype commits only valid unambiguous collection-date mismatches to the local mock record, reads it back and audits again in the same SQLite transaction. Missing or uncertain originals and identity changes require human investigation. Review identities are not authenticated. No customer data, live LIMS writes or actual printer/scanner activity.

- DOC-005/006: Independent comparisons and persistent workflow states; evidence-backed corrective events with before/after records and verified audit IDs. Extend to authorized rule sets and real records after qualification.
- DOC-009/012: Distinct read and write authorization contracts, actual Element lookup/write capabilities to verify with IT and vendor. Intake must not be prerequisite for audits. No automatic correction approval.
- DOC-011: Separate scanner and audit animations tied to results; physical scanner acquisition, folder configuration, verified archive transfers and restart/retry management remain pending.
- DOC-014: Label printing integration: use authoritative LIMS sample IDs and approved label templates, quantities/container association, printer settings, controlled reprints and logging. Human collects, inspects and labels physical samples; no physical handling automation. Pending vendor and hardware qualification.
- DOC-015: Historical QA/QC, trend analytics, systematic error detection and configurable company rules; standalone historical mock queue implemented, broader analysis pending.

Performance: one animated workflow at a time per client, bounded 100-job queue view, background synthetic processing, no new dependencies. Local synthetic correction transaction uses small evidence files; real remote writes require separate durable idempotency, conflict checking, verification and recovery engineering. Benchmark on actual workstations before making performance claims.

## DOC-003 usability and onboarding increment

Batch identifier DOC-003 does not replace the existing DOC-003 barcode requirement. QA/QC results now link to the original evidence and structured correction review; pending review search and explicit date correction selection preserve evidence-supported write constraints. Manual transcription controls are collapsed by default. First-launch setup records organization and preferred agent mode locally, with an explicit standard-mode limitation warning; Agent Studio can change these preferences later. No provider is configured, no credentials are collected, and intelligent mode does not enable inference. DOC-008 qualification remains required before AI activation. Actual company audit profiles await authorized blank forms and supervisor requirements. No new dependencies.

## DOC-004 company intelligence increment

DOC-005/007: local immutable COC profile versions, content-addressed blank templates, page-relative field regions and optional target field names, required/optional/prohibited defaults and exact conditional overrides. Missing/uncertain condition evidence and contradictory applicable exceptions require review; no silent waiver. Local explicit approval/restore records a reviewer and qualification note, does not authorize live processing. Manual transcription rule testing is independent of mock audit workflow. Agent instructions are persisted as text only: no LLM invocation, automatic rule generation, automatic form classification, OCR, PDF rendering, repeated-row extraction, SOP retrieval, or automatic learning. Approved profiles are not yet consumed by intake or the production audit pipeline; existing synthetic scenarios remain unchanged. UI supports visual image rectangle mapping and numeric PDF coordinates. First-launch intelligent preference navigates to profile setup. Future work: profile qualification datasets, rule scope and priority, approved-version resolution in both independent pipelines, structured AI proposals and feedback review, role authentication and tenant isolation. No new dependencies; local database and synthetic data only.

## DOC-005 structured reconciliation and agent conversation increment

Adds a separate qualification workspace for automatic exact work-order retrieval from a synthetic reference, multi-sample identity checks, bidirectional field and requested-analysis comparisons, selected approved profile presence rules and an advisory categorical example comparison API. No approved profile blocks a clean result. Profile selection is manual in qualification; not automatic form recognition. Example persistence and qualification datasets remain pending. Agent Studio conversation stores local messages and contextual feedback proposals (false positives and missed errors, scoped to instance/client/profile/company/conditional); no AI replies or automatic policy changes. Existing two-field animated pipeline and correction engine remain unchanged pending migration to the richer structured schema. No OCR, live LIMS, network, model inference, or production authorization. Developer scenarios are collapsed by default. DOC-005/007/008/009/015 remain open for integration, example management, authenticated approval, model qualification, and operational deployment.

## DOC-006 agent runtime and operation-specific approvals

Local Ollama-compatible loopback inference is opt-in, on a separately installed model server; no model is bundled or downloaded. The desktop sends bounded relevant approved-profile knowledge, selected verified audit findings, recent conversation and a bounded synthetic queue inventory to the chosen local server. No cloud endpoint is implemented; a local server is not a guarantee of privacy if independently configured to forward requests. Use synthetic data only. The runtime stores responses with provenance, and keeps network inference off the GUI thread. Model responses can propose exactly one allowlisted audit or evidence-backed date correction on a synthetic job. The application derives and displays the precise scope and change from the current record; user approval is explicit, one-time, revision/snapshot bound, and persisted with decision and outcome. Denial, stale state, unsupported operations and replay are rejected. Existing deterministic transaction and re-verification checks remain authoritative. Interrupted executing entries must be inspected, not automatically retried. No authenticated roles, live Element writes, regulatory signoff, unrestricted tools, company rule activation through chat, actual OCR, or autonomous background agent service yet. Future: authenticated authorization, rule-draft and rule-approval tools, batched approval previews, action history workspace, remote company agent service, credential and tenancy controls, model qualification and structured pipeline migration.

## DOC-007 local workstation inference setup

Standalone CPU-first operation is the default; no dedicated host is required. Discover installed Ollama models using the loopback API, choose one, configure CPU threads and context size, optionally enable GPU, and persist the local opt-in. RAM and core detection suggest conservative presets; these are not hard memory or CPU limits. Request model unloading after each reply. Local runtime installation and model download remain manual, no installer or model weights are bundled. Explicit cloud tags are excluded, but a separately configured runtime must be trusted and verified offline before real data use. Model inference and hardware performance need native qualification; existing synthetic-only action authorization remains unchanged. Future: guided verified runtime provisioning, bounded total context with explicit evidence omissions, reliable cancellation, low-memory benchmarks, OCR and authenticated live integration.

### DOC-008 — Managed standalone inference (development)
- Windows x64 CPU-only engine and small Qwen GGUF model installed from Agent Studio after explicit download consent. Pinned llama.cpp b13071 and model SHA-256; no Ollama installation or external host required. The engine is an ephemeral authenticated loopback child process, stopped after every response. Existing authorization gateway remains authoritative.
- Model and binary downloads reside under the local ledger directory, outside the source repository by default. Inference requires no network after setup. Standard mode does not need the downloads.
- Qualification gate: verify real Windows install, response, process exit, offline repeat, CPU/RAM use, model accuracy, license/redistribution notices, and corrupted download recovery. No claim of real inference or production qualification until tested. CPU-only first; GPU acceleration and packaged offline distribution remain future work.
- Upstream engine: https://github.com/ggml-org/llama.cpp/releases/tag/b13071 (MIT). Model: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF (review model license before distribution). Runtime artifacts are downloaded, not included in patch.

### DOC-009 — Local agent usability and memory

- Fresh chat session on each launch, with previous conversations retained locally and reopenable. Historical chats are not automatically injected into new sessions.
- Explicitly saved advisory memory notes in the local `agent_memory` directory; bounded relevance retrieval, separate from approved policy. Notes never grant permissions or modify rules. Automatic memory distillation and note management remain future work.
- The DocArchWizard identity, chat bubbles, independent chat text size, streaming and stop controls, CPU performance presets and idle model unloading. Actual Windows inference latency, cancellation and native UI qualification remain required. GPU support requires a verified compatible runtime and is not included in this batch.

### DOC-010 — Application intelligence and saved-record analysis

- Read-only local application snapshot with exact work-order lookup, aggregate queue counts, current audit findings and separately identified historical/qualification audit events. Evidence digest checked before findings are included. The agent knows its host application and mock-LIMS boundary. Broad saved-record analysis uses deterministic reports, not invented model statistics; other record questions receive bounded relevant records in their model context. No new audit is run by a report. Explicit operation requests continue through the existing one-time authorization gateway.
- Qualification: the user's question “Can you analyze the demo chain of custodies within the database?” returns actual local counts, discrepancies and audit references, even if model reasoning is weak. Test empty database, tampering, exact identifiers, historical versus current state, scope limits and operation non-execution. Native chat and real model follow-up qualification remain required. No live Element access, OCR or whole-database raw document interpretation. Aggregate counts cover all queue records; detailed analysis is bounded and omissions disclosed.

### DOC-011 — Authorized synthetic workflow orchestration

- Explicit chat requests can propose loading four historical demo COCs, auditing a bounded queue (up to 20 exact existing jobs), or loading and auditing four new demo COCs together. These recognized requests bypass model inference; approval previews state the fixed scope, and each request is single-use. The user can deny or cancel. No automatic corrections or live Element access. Existing single-job tools retain their previous authorization controls.
- Batch database changes and the completed action receipt share a transaction. Stale snapshots and invalid original evidence abort the batch; preserved evidence blobs may remain after rollback. Results include actual counts, work-order IDs, audit references and discrepancies; correction and audit history views refresh after execution. The existing two-field synthetic workflow engine is used, not the separate comprehensive qualification engine.
- Qualification: exact reported chat request, no mutation before approval, denial/replay, stale records, fixed scope despite new arrivals, transaction rollback, evidence tampering, bounded queue, read-only and negated requests. Native Qt operation review and real-model routing remain to be qualified. This is a narrow command router, not unrestricted model planning; unsupported requests do not gain new capabilities. Authenticated roles, real document extraction, richer operational audit schema, generalized tool planning and live integration remain outstanding.

### DOC-012 — Conversation-linked operation memory and centralized workspaces

- Persist the initiating conversation ID alongside new operation proposals; completed receipts remain in the existing durable operation ledger. Follow-up questions about errors/results use the latest completed operation in that conversation, checking audit provenance and original evidence before reporting. Explicit operation-number lookup supports historical retrieval across chats. Existing unlinked operations remain accessible by explicit operation ID; they are not guessed into a session. Pending/denied actions do not count as results. Historical receipts are not new audits or current compliance claims.
- Supply bounded verified operation context to conversational inference. Recognized result questions bypass model inference for factual reporting; no additional execution permission or live LIMS access is granted.
- Four global workspace tabs: Quality Workspace, The DocArchWizard, Agent Studio, Settings. Dedicated conversation history and quick-action composition; runtime controls moved to Agent Studio. Operation notices provide a review button using the existing one-time approval dialog. Native Qt and real-model behavior remain qualification gates. No model or GPU upgrade in this batch.

### DOC-013 — Readable audit summaries and local account foundation

- Saved-record and operation reports present concise counts, finding categories and recommended next actions first; technical evidence and historical details remain expandable. Keep sample scope distinct from entire queue counts; never imply new auditing or live Element access. Plain text rendering only, no untrusted HTML execution.
- First interactive launch requires creating a local Administrator account, subsequent launches require sign-in. Salted scrypt password hashes, temporary failed-login lockout, administrator password confirmation for account management, creation/reset/deactivation and profile display/sign-out. Administrator and Operator are provisional roles; Operator has synthetic workspace operations but cannot manage accounts or access Agent Studio configuration. Selected approval dialogs use the signed-in username. Sign-out closes the app; relaunch to switch accounts.
- Not production RBAC: local files/database are accessible to the OS user; no tamper-resistant identity boundary, per-user conversation isolation, server sessions, password recovery, comprehensive action attribution, or granular operational permissions yet. Do not use real client data. Before live LIMS connection, implement engine-enforced per-operation authorization, admin recovery, OS ACLs, session lifecycle, durable account activity, user-isolated chat history, and qualification. DOC-014/015 remain security milestones.

### DOC-014 — Theme consistency and chat keyboard controls

- Central appearance tokens for six full palettes, independent accent overrides, live appearance preview and persisted settings on Apply. Theme-aware workspace/scroll surfaces, readable settings section headings, chat bubbles and animated pipeline surfaces/buttons; semantic finding colors remain distinct. Sign-in dialog uses saved appearance. Runtime status reflects presence of installed files, not a claim of model qualification.
- Enter sends, Shift+Enter inserts newline; optional Ctrl+Enter sending under Settings. Empty messages and active-worker duplicate submissions are rejected; Escape cancels generation in the chat workspace. Focus restored after sending/completion. Preserve all existing account and agent safeguards.
- Qualification: palette distinction and contrast tests, Qt keyboard and palette regression. Native rendering and keyboard behavior require Windows verification. Custom color editor, GPU inference, and granular security/engine-level authorization remain outstanding; this appearance batch does not satisfy the earlier security milestone.

### DOC-015 — Verified discrepancy cards and separate development/distribution workspaces

- Render new operation receipts and receipt-based follow-ups as native summary counts and individual findings with source/reference values, plain-language next actions, verified evidence inspection, navigation to the current correction record, and expandable identifiers. Unverified results are counted separately; historical results do not imply current compliance. Older chat messages without receipt links retain the previous text renderer. No new authorization or real Element capability.
- Python launches use a fresh temporary development workspace, including database, accounts, preferences, evidence, conversations and memory. Normal exit cleans that session; abnormal termination can leave isolated orphan directories, never reused. Reuse the existing prototype model cache only; do not migrate or delete legacy data. Frozen executable launches use a separate persistent distribution directory, including independent preferences and model installation. Packaging and native Qt qualification remain outstanding. No production data is authorized in either mode yet.

### DOC-016 — Cumulative pipeline history and bounded conversational intent

- Intake and QA/QC show cumulative unique work orders from the workspace database, including agent-created records and current correction dispositions. New processing batches do not clear previous records. Exact counts are separate from the newest 500 matching rows; filter by disposition or search all saved work-order IDs; failed processing messages are retained in memory (up to 100). This is current-record history, not a full per-batch event log. Development isolation remains unchanged.
- Support explicit synthetic creation requests, short follow-ups using the most recent user message, separate synthetic intake operations, and conditional audit-or-create proposals. Conditional creation checks pending queue emptiness again inside the execution transaction. All mutations still require one-time approval; no unrestricted model tools or live LIMS writes.
- Reflect local agent configuration, installed runtime, setup and chat activity in both pipelines. Distinguish available conversational inference from deterministic synthetic auditing and intake. Selected verified QA/QC records can be discussed in the central chat with their full saved findings. No automatic AI extraction, rule application to the two-field pipeline or autonomous AI-assisted auditing is claimed. Native Qt, general language-model intent, engine-level roles, and actual COC/Element qualification remain outstanding.

### DOC-017 — Developer AI qualification and curated synthetic training corpus

- Separate developer-only `ai_dev` package; no desktop dependency, inference installation or model weight change. Benchmark the bounded router, full agent without inference, or installed managed CPU model using isolated synthetic ledgers. Score expected tool proposals, basic conversational requirements, forbidden claims and absence of workflow mutation; retain raw replies and latency. Missing model inference is explicitly not evaluated. Never execute proposed actions in this benchmark.
- Hand-authored training and holdout cases with stable IDs; export only curated training conversations in JSONL. This is a seed corpus, not sufficient for fine-tuning. Holdout cases are visible to developers and must not be used for training or prompt tuning; establish a fresh blind qualification corpus before model promotion. No customer documents, credentials, chats or company memory are collected.
- Next: compare real local model runs, manually adjudicate errors, extend independently reviewed datasets, benchmark CPU latency and memory on actual lab hardware, then experiment with LoRA/QLoRA in a separate training environment. Verify artifact licensing and quantization accuracy before embedding a custom model. Document processing and Element qualification remain outstanding; this development batch does not modify production agent behavior.
