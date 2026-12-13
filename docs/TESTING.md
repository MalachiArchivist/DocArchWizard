# DOC-001 qualification

From the existing activated Python 3.12 environment:

```powershell
python -m compileall -q docarchwizard tests
python -m unittest discover -s tests -v
python -m docarchwizard --demo
python -m docarchwizard
```

Seven demo cases are available in the desktop selector. Load each and select Compare and record audit. Only Clean comparison should be a match; Wrong order, Ambiguous label and Unreadable label must block; Wrong sample, Illegible sample and Missing date require review. Inspect findings, then history and review notes; close and reopen, check persistence. Export to a fresh JSON filename; verify the evidence integrity flag. No real records. Open a synthetic PNG/JPEG and manually transcribe the label and fields. Try an invalid image and a PDF; neither should enable auditing through this preview. No actual barcode or PDF rendering is claimed.

Data location on Windows: `%LOCALAPPDATA%\D-ArchWizard\DocArchWizard\prototype`. The database and evidence copies remain after closing or reversing the source patch. Do not delete to reset without checking the contents. Demo text is generated from fictional fixtures, not scanned evidence.

Container checks: compilation, 17 pure Python tests and seven CLI cases passed. One Qt smoke test skipped because PySide6 is not installed here. Run native tests before committing. No memory/startup benchmarks have been collected.

DOC-003 native checks: launch normally and confirm first-run onboarding, select standard mode, restart and verify preference persistence; reopen Agent Studio and change preference. Run independent QA/QC, double-click both a registered result and a held result and verify correct work order and evidence. Search pending work orders; uncheck the proposed date or enter a different date and confirm commitment is disabled. Confirm valid date correction still requires reviewer and confirmation and produces a verified audit. Expand manual transcription in QA/QC Review and run the seven synthetic cases. Check light/dark progress styling. No production data.

DOC-004: Agent Studio → Document profiles & rules. Upload a synthetic PNG/JPEG blank, drag a rectangle to map a field, add a default rule and an exact conditional exception, save a draft, test manual values, approve with reviewer/note, edit and save a new version, restore the older version. PDF upload preserves original but no preview. Verify missing/uncertain context requires review, conflicting overrides require review, and older versions retain their original template. No profile runs automatically in the synthetic QA/QC pipeline. Qt native interaction and performance qualification pending.
