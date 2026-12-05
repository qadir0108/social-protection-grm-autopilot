# Social Protection GRM Autopilot

Grievance redress and payment assurance for national cash-transfer programmes (for example BISP in Pakistan, financed with World Bank support), built as **5 n8n workflows (104 nodes)** on the programme's **on-premise Oracle Database on Exadata** with **Claude** for translation, classification and summaries, and **officers deciding every case**.

![Solution architecture](docs/images/arch-00-social-protection-grm.png)

| # | Workflow | What it does | Gates |
|---|----------|--------------|-------|
| 1 | Grievance Intake & Triage | SMS, WhatsApp, portal, field tablets → tokenise CNIC → translate (Urdu / Roman Urdu) → 7 category lanes with evidence | 6 (incl. two maker-checker pairs) |
| 2 | Beneficiary Messaging (Urdu / English) | Approved templates only, case number and helpline | GRM desk (shadow mode) |
| 3 | Monthly Payment Reconciliation | One SQL statement on Exadata matches disbursements with bank settlements; Claude explains exceptions | finance controller |
| 4 | Donor Results Reporting (DLIs) | Quarterly indicators from SQL; Claude drafts narrative | M&E lead |
| 5 | Error Handler | Alert, audit, re-queue failed intake | — |

**Design document** (with readable n8n canvas sections on landscape pages): [docs/Social-Protection-GRM-Autopilot-Design.pdf](docs/Social-Protection-GRM-Autopilot-Design.pdf), with an architecture diagram per workflow, n8n screenshots, the gate register and the node inventory.

## On-premise Oracle on Exadata

- n8n's native Oracle Database node with bind variables; no string-built SQL.
- Reads from `GRM_RO` views on an Active Data Guard standby; writes only through PL/SQL packages (`GRM_PAY.PKG_REISSUE`, `REGISTRY.PKG_HOUSEHOLD`, `REGISTRY.PKG_RESURVEY`, `GRM_PAY.PKG_RECON`, `GRM_ME.PKG_RESULTS`); the n8n user has no table grants.
- Reports stored in Oracle and mail via the programme's SMTP server: no Google Drive/Sheets, no cloud copies of household data.
- Audit in `GRM_AUDIT.AUDIT_LOG` on every path, including hand-offs to people.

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

Import into n8n with `n8n import:workflow`; set `CASE_API_URL`, `BIOMETRIC_API_URL`, `SMS_GW_URL`, `GRM_MAIL_FROM`, `CNIC_SALT`, plus Oracle Database (primary + standby), SMTP, Slack and Anthropic credentials. Workflows import inactive.

AI transformation blueprint for BISP by Kamran Qadir, who was Software Development Consultant on the Benazir Income Support Programme (BISP) platform, 2012–2016: the grievance, payment and reporting processes he worked on, re-designed with AI agents, n8n and human approval gates. Independent work; it contains no beneficiary data. MIT licence.

---

## About the author

**Kamran Qadir** is a software, AI and data consultant and the founder of [Transynq](https://transynq.io), a transport management system.

- [Case study: grievance redress and payment assurance](https://kamranqadir.com/projects/social-protection-grm-autopilot)
- [Social protection MIS consulting](https://kamranqadir.com/consulting/public-sector/social-protection-systems)

[kamranqadir.com](https://kamranqadir.com) · [More repositories](https://qadir0108.github.io/open-source/) · [LinkedIn](https://www.linkedin.com/in/kamranqadir)
