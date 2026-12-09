# AI grievance redress and payment assurance for cash-transfer programmes

By [Kamran Qadir](https://kamranqadir.com), software, AI and data consultant and founder of [Transynq](https://transynq.io), a transport management platform. This page explains the Social Protection GRM Autopilot in plain language. The workflows are in [`workflows/`](../workflows) and the [README](../README.md) has the setup steps.

## The problem

National cash-transfer programmes such as BISP in Pakistan receive complaints by SMS, WhatsApp, a portal and field tablets, often in Urdu or Roman Urdu. Staff must triage each grievance, re-issue payments safely, reconcile disbursements with bank settlements every month and report results to donors. Much of that work is repetitive and slow.

## What the solution does

Five n8n workflows (104 nodes) automate the repetitive parts and hand every decision to a person:

1. **Grievance Intake and Triage.** Tokenises the CNIC, translates the complaint and sorts it into one of 7 category lanes with its evidence. It has 6 approval gates, including two maker-checker pairs.
2. **Beneficiary Messaging (Urdu and English).** Uses approved templates only, with the case number and helpline. It starts in shadow mode, reviewed by the GRM desk.
3. **Monthly Payment Reconciliation.** One SQL statement on Exadata matches disbursements with bank settlements, and Claude explains the exceptions. The finance controller approves.
4. **Donor Results Reporting (DLIs).** Quarterly indicators come from SQL and Claude drafts the narrative for the M&E lead to review.
5. **Error Handler.** Alerts, audits and re-queues failed intake.

## Why it is safe

- AI never decides eligibility, and no benefit is automatically denied or reduced.
- Data stays on the programme's on-premise Oracle Database on Exadata. Reads use `GRM_RO` views on a standby; writes go only through PL/SQL packages.
- The CNIC is tokenised with a salted hash before models, logs and Slack; phone, IBAN and email are redacted.
- A kill switch (`GRM_AUTOMATION_PAUSED`), prompt-injection quarantine, fail-closed gates and an audit of every step and approver apply throughout.

The [design document](Social-Protection-GRM-Autopilot-Design.pdf) has an architecture diagram per workflow, n8n screenshots, the gate register and the node inventory.

## Who built it

Kamran Qadir was Software Development Consultant on the Benazir Income Support Programme (BISP) platform, 2012 to 2016. This blueprint re-designs the grievance, payment and reporting processes he worked on with AI agents, n8n and human approval gates. It is independent work and contains no beneficiary data.

## Learn more

- [Case study: grievance redress and payment assurance](https://kamranqadir.com/projects/social-protection-grm-autopilot) and its [design page](https://kamranqadir.com/projects/social-protection-grm-autopilot/design)
- [Social protection systems consulting](https://kamranqadir.com/consulting/public-sector/social-protection-systems)
- [Government digital services consulting](https://kamranqadir.com/consulting/public-sector/government-digital-services)
- [BISP beneficiary management project](https://kamranqadir.com/projects/bisp-beneficiary-management)
- [Social protection MIS modules explained](https://kamranqadir.com/insights/social-protection-mis-modules)
- [Business process automation consulting](https://kamranqadir.com/consulting/ai-automation/business-process-automation)
- [More open-source repositories](https://qadir0108.github.io/open-source/), [LinkedIn](https://www.linkedin.com/in/kamranqadir)

MIT licence. If you reuse this work, please link back to [kamranqadir.com](https://kamranqadir.com) or [transynq.io](https://transynq.io).
