# Social Protection GRM Autopilot

Grievance redress and payment assurance for national cash-transfer programmes (for example BISP in Pakistan, financed with World Bank support), built as **5 n8n workflows (106 nodes)** with **Claude** for translation, classification and summaries, and **officers deciding every case**.

![Solution architecture](docs/images/arch-00-social-protection-grm.png)

| # | Workflow | What it does | Gates |
|---|----------|--------------|-------|
| 1 | Grievance Intake & Triage | SMS, WhatsApp, portal, field tablets → tokenise CNIC → translate (Urdu / Roman Urdu) → 7 category lanes with evidence | 6 (incl. two maker-checker pairs) |
| 2 | Beneficiary Messaging (Urdu / English) | Approved templates only, case number and helpline | GRM desk (shadow mode) |
| 3 | Monthly Payment Reconciliation | Disbursement vs bank settlements; Claude explains exceptions | finance controller |
| 4 | Donor Results Reporting (DLIs) | Quarterly indicators from SQL; Claude drafts narrative | M&E lead |
| 5 | Error Handler | Alert, audit, re-queue failed intake | — |

**Design document:** [docs/Social-Protection-GRM-Autopilot-Design.pdf](docs/Social-Protection-GRM-Autopilot-Design.pdf), with an architecture diagram per workflow, n8n screenshots, the gate register and the node inventory.

## Do-no-harm rules

- No automated denial or reduction of any benefit; AI never decides eligibility.
- CNIC tokenised with a salted hash (`CNIC_SALT`) before models, logs and Slack; phone, IBAN and email redacted.
- Maker-checker for payment re-issue and household record changes.
- Fraud and staff complaints are confidential to the fraud unit / complaints cell.
- Kill switch `GRM_AUTOMATION_PAUSED`, prompt-injection quarantine, fail-closed gates, audit of every step and approver.

## Run it

```bash
python tools/build_workflows.py      # workflows/*.json
python tools/build_doc.py            # PDF via headless Chrome; diagrams from tools/archdiagrams.py
```

Import into n8n with `n8n import:workflow`; set `CASE_API_URL`, `REGISTRY_API_URL`, `PAYMENTS_API_URL`, `BIOMETRIC_API_URL`, `SMS_GW_URL`, `CNIC_SALT` and credentials. Workflows import inactive.

Illustrative reference design; not affiliated with BISP, the Government of Pakistan or the World Bank. MIT licence.
