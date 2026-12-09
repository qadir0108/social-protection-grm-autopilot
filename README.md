# Social Protection GRM Autopilot

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![n8n](https://img.shields.io/badge/built%20with-n8n-ea4b71)](https://n8n.io)
[![Claude](https://img.shields.io/badge/AI-Claude-d97757)](https://www.anthropic.com/claude)

**By [Kamran Qadir](https://kamranqadir.com), software, AI and data consultant and founder of [Transynq](https://transynq.io), a transport management platform.** Read the [case study](https://kamranqadir.com/projects/social-protection-grm-autopilot) or see [social protection systems consulting](https://kamranqadir.com/consulting/public-sector/social-protection-systems) | [kamranqadir.com](https://kamranqadir.com) | [transynq.io](https://transynq.io)

**Contents:** [Workflows](#workflows) | [On-premise Oracle on Exadata](#on-premise-oracle-on-exadata) | [Do-no-harm rules](#do-no-harm-rules) | [Run it](#run-it) | [FAQ](#faq) | [About the author](#about-the-author) | [Related guides and services](#related-guides-and-services)

Grievance redress and payment assurance for national cash-transfer programmes (for example BISP in Pakistan, financed with World Bank support), built as **5 n8n workflows (104 nodes)** on the programme's **on-premise Oracle Database on Exadata** with **Claude** for translation, classification and summaries, and **officers deciding every case**.

![Solution architecture](docs/images/arch-00-social-protection-grm.png)

## Workflows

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

## FAQ

### What is the Social Protection GRM Autopilot?
It is an AI transformation blueprint for grievance redress (GRM) and payment assurance in national cash-transfer programmes, built as 5 n8n workflows on the programme's on-premise Oracle Database on Exadata. Claude handles translation, classification and summaries, and officers decide every case. The [case study](https://kamranqadir.com/projects/social-protection-grm-autopilot) explains the thinking behind it.

### How does an AI grievance redress system work for a cash-transfer programme?
Complaints arrive by SMS, WhatsApp, portal and field tablets. The intake workflow tokenises the CNIC, translates Urdu and Roman Urdu, and sorts each case into one of 7 category lanes with its evidence, with 6 approval gates including two maker-checker pairs. Further workflows handle beneficiary messaging, monthly payment reconciliation and donor results reporting.

### Which tools does it use?
n8n runs the workflows, with its native Oracle Database node using bind variables, plus SMTP and Slack. Claude is used for translation, classification, exception explanations and report narratives. Data stays on the programme's on-premise Oracle Database on Exadata, with no Google Drive/Sheets and no cloud copies of household data.

### How does it stay safe with beneficiary data?
There is no automated denial or reduction of any benefit, and AI never decides eligibility. The CNIC is tokenised with a salted hash before reaching models, logs and Slack, and phone, IBAN and email are redacted. The n8n database user has no table grants and writes only through PL/SQL packages, and every step and approver is audited.

### Can it be adapted to another programme or country?
The workflows are generated by `tools/build_workflows.py`, and the README lists the settings to configure: case, biometric and SMS gateway endpoints, the mail sender, the CNIC salt, and Oracle, SMTP, Slack and Anthropic credentials. The design is written for BISP in Pakistan, so other programmes need their own mapping of categories, gates and data sources. See [government digital services consulting](https://kamranqadir.com/consulting/public-sector/government-digital-services) for adapting it.

### Does it contain real beneficiary data?
No. It is independent work and contains no beneficiary data. It is a blueprint of the grievance, payment and reporting processes that Kamran Qadir worked on as Software Development Consultant on the BISP platform, re-designed with AI agents, n8n and human approval gates.

### Who can build something like this for me?
Kamran Qadir designs and builds this kind of system. Start with [social protection systems consulting](https://kamranqadir.com/consulting/public-sector/social-protection-systems), the related [BISP beneficiary management project](https://kamranqadir.com/projects/bisp-beneficiary-management), or [business process automation](https://kamranqadir.com/consulting/ai-automation/business-process-automation).

---

## About the author

**Kamran Qadir** is a software, AI and data consultant with 18+ years of experience, based in Islamabad and working remotely worldwide. He is the founder of [Transynq](https://transynq.io), a transport management platform he is building.

- Website: [kamranqadir.com](https://kamranqadir.com)
- [Case study: grievance redress and payment assurance](https://kamranqadir.com/projects/social-protection-grm-autopilot) and its [design page](https://kamranqadir.com/projects/social-protection-grm-autopilot/design)
- [Social protection MIS consulting](https://kamranqadir.com/consulting/public-sector/social-protection-systems)
- LinkedIn: [linkedin.com/in/kamranqadir](https://www.linkedin.com/in/kamranqadir)
- GitHub: [@qadir0108](https://github.com/qadir0108)
- [More repositories](https://qadir0108.github.io/open-source/)

## Related guides and services

- [Social protection systems consulting](https://kamranqadir.com/consulting/public-sector/social-protection-systems)
- [Government digital services consulting](https://kamranqadir.com/consulting/public-sector/government-digital-services)
- [Development sector software consulting](https://kamranqadir.com/consulting/public-sector/development-sector)
- [Social protection MIS modules explained](https://kamranqadir.com/insights/social-protection-mis-modules)
- [BISP beneficiary management project](https://kamranqadir.com/projects/bisp-beneficiary-management)
- [Business process automation consulting](https://kamranqadir.com/consulting/ai-automation/business-process-automation)
- [AI integration and agents consulting](https://kamranqadir.com/consulting/ai-automation/ai-integration-agents)
- [Database engineering consulting](https://kamranqadir.com/consulting/data-analytics/database-engineering)
- [Dashboards and BI consulting](https://kamranqadir.com/consulting/data-analytics/dashboards-bi)
- [Transynq MCP server (26 read-only tools)](https://kamranqadir.com/projects/transynq-mcp-server)

## License

MIT, see [LICENSE](LICENSE). If you reuse or adapt this work, please link back to [kamranqadir.com](https://kamranqadir.com) or [transynq.io](https://transynq.io).
