# DOC-021: raster review pilot
In the development workspace, generate a small PNG batch in Synthetic Laboratory.
Open Document Scanner, configure Tesseract if needed, then select **Scan and
reconcile synthetic batch** and choose the batch root (not the documents folder).
Each raster page is preserved and scanned independently. Manifest hashes and
OCR-derived exact identities/page numbers must agree before mock reference lookup.
The scanner never reads evaluation_keys. Saved audits appear in Audit History;
provenance includes page digests, extracted coordinates, and machine duration.
All results remain unverified and require review. Failed orders are reported
separately. Re-running a batch creates additional audit history, not LIMS writes.
No actual company profile recognition, intake registration, agent batch execution,
or production financial claims are implemented in this increment. OCR confidence
thresholds are conservative heuristics, not validated accuracy probabilities.
