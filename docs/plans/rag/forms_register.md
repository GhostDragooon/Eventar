# B9 forms register (Track B: submission forms, fill masters)

Separate from the corpus inventory (Track A: rule sources, `B9-S2-B.md`). A form here is a master that is filled in place and never regenerated. No corpus or form text in this file: SHA-256, origin and status only. Last updated 2026-12-13.

| Form | Accreditor | Version | SHA-256 | Origin | Contract | Dossier | Scope |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HKCP CME Application Form (DOCX, flat, no content controls) | Hong Kong College of Physicians (HKCP) | None printed in the form. Local file name says 30 April 2024; document properties created 2024-05-03 | `f7ab8dc2008aadd009e80ea743fa0d47fc0351b70a0cb68e929dd8e1bb503200` | hkcp.org document download, retrieved 2026-12-07 (exact URL in `B9-S2-B.md`) | `contract_hkcp_v1.json` (scratch-demo, gitignored): 50 fields, 40 dossier, 3 rule_derived, 7 organiser_only; 20 of 20 form-label eval cases located. Draft: one reading pending (hours rule treats breaks as part of the span) | Schema v1 drafted from the contract (40 keys, 19 required). **No real dossier.** A placeholder test dossier (invented values, marked test data) exists for the fill path only | **POC** |
| Fellow's meeting CME form (DOCX, 23 tables, flat) | Not recorded; document creator tag reads `hkcr` | None printed | `10ab17cf8a1938c387cc250cd9b98d8f14fc84b8cbf4233666d625f3ee0b64b8` | **Untraced**: no URL or retrieval date recorded | None | None | Out of scope |
| Claim form for CME/CPD accreditation for a fellow (PDF, fillable, 17 AcroForm fields) | HKCORL per the file name | 2025 per the file name | `98f4947bec344e9b90f3708cc65eb51bead7fb30f4a3c60a7f9525c8842a731f` | **Untraced**: no URL or retrieval date recorded | None | None | Out of scope |

Notes
- The HKCP form also exists byte-identical under a second local name (`HKCP CME Application Form (30 April 2024).docx`, same SHA-256). One form, two copies.
- The POC is complete only when this form is filled from one real dossier with every rule-derived field cited to the rule corpus. Blockers: a real event dossier (Ivan names the event and supplies its source documents); the real past submissions and accreditor responses Stage 0 asked for.
- Source classes in the contract: `dossier` (verbatim span from the event dossier), `rule_derived` (calculation from dossier inputs, with the rule clause), `organiser_only` (never filled by the system). Rule-derived fields today: the per-day CME/CPD hours, rule clause HKCP Guidelines 2026-2028 section 5.2(a).
