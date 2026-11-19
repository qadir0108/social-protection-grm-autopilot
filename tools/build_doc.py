"""Social Protection GRM Autopilot design document.  python tools/build_doc.py -> docs/Social-Protection-GRM-Autopilot-Design.pdf"""

from pathlib import Path

from designdoc import build

ROOT = Path(__file__).resolve().parent.parent
SYSTEMS = {"CASE_API_URL": "GRM case management system", "BIOMETRIC_API_URL": "Biometric verification service",
           "SMS_GW_URL": "SMS gateway (Urdu / English)", "oracleDatabase": "Oracle Database on Exadata (on-premise): registry, payments, GRM, audit",
           "emailSend": "Programme mail server (SMTP)"}

BEFORE = """
<h2>1. Context</h2>
<p>National cash-transfer programmes such as BISP in Pakistan pay millions of women every quarter, usually with financing from partners such as
the World Bank. Their grievance redress mechanism (GRM) is where problems surface: a payment that did not arrive, a failed fingerprint at the
payment point, an agent who took a cut, a household wrongly found ineligible, a wrong phone number or address. Financing agreements usually
track GRM performance and payment results as indicators, so slow or unexplained grievances cost the programme money as well as trust.</p>
<p>Typical problems: grievances arrive on several channels, mostly in Urdu or Roman Urdu; triage is manual; evidence is spread across the
registry, the payment ledger and biometric logs; beneficiaries hear nothing for weeks; and quarterly reporting to the financing partner is
assembled by hand.</p>
<h2>2. The outcome</h2>
<p>Five n8n workflows register every grievance with a case number, translate and classify it with Claude, gather the evidence for the officer,
and keep the beneficiary informed in Urdu with approved templates. Officers make every decision about eligibility, payments and records;
automation prepares the case. Payment reconciliation and the quarterly results report run on schedules with sign-off.</p>
<table><tr><th>Measure</th><th>Today (typical)</th><th>Target</th></tr>
<tr><td>Time to register and acknowledge</td><td>days (manual entry)</td><td>minutes, with case number by SMS</td></tr>
<tr><td>Officer time per case</td><td>collects evidence from 3 systems</td><td>evidence summary ready; officer decides</td></tr>
<tr><td>Fraud reports (agent deductions)</td><td>mixed with other complaints</td><td>confidential lane to the fraud unit within the hour</td></tr>
<tr><td>Quarterly results report</td><td>weeks of spreadsheet work</td><td>SQL indicators + drafted narrative, M&amp;E approves</td></tr></table>
<h2>3. Data platform: on-premise Oracle on Exadata</h2>
<p>The beneficiary registry, payment ledger, grievance cases, M&amp;E indicators and the automation audit log all live in the programme's
on-premise Oracle Database on Exadata. n8n runs inside the same government network and uses n8n's native Oracle Database node.
Nothing about a household is copied to a cloud database or file store: reports are stored in Oracle and mail goes through the programme's own SMTP server.</p>
<table><tr><th>Concern</th><th>Design</th></tr>
<tr><td>Reads</td><td>Read-only <code>GRM_RO</code> views on an <b>Active Data Guard</b> standby, so lookups and reporting never load the payment primary.</td></tr>
<tr><td>Writes</td><td>Only through PL/SQL packages on the primary (<code>GRM_PAY.PKG_REISSUE</code>, <code>REGISTRY.PKG_HOUSEHOLD</code>, <code>REGISTRY.PKG_RESURVEY</code>, <code>GRM_PAY.PKG_RECON</code>, <code>GRM_ME.PKG_RESULTS</code>). The n8n user has <code>EXECUTE</code> on these and <b>no table grants</b>; the packages re-check maker and checker roles.</td></tr>
<tr><td>Bulk work</td><td>Monthly reconciliation of millions of payments is one SQL statement on Exadata (full outer join, smart scan); n8n receives the summary and at most 400 exceptions.</td></tr>
<tr><td>Security</td><td>Bind variables everywhere (no string-built SQL); Transparent Data Encryption; Data Redaction / VPD on CNIC and phone columns for any other consumer; Database Vault realm around registry and payment schemas.</td></tr>
<tr><td>Audit</td><td><code>GRM_AUDIT.AUDIT_LOG</code> rows from every workflow path, plus Oracle Unified Auditing on the database side.</td></tr>
<tr><td>Outside the network</td><td>Only Claude API calls (redacted, tokenised text) and the SMS gateway leave the network, through the outbound proxy.</td></tr></table>
<h2>4. Design principles</h2>
<ul>
<li><b>People decide.</b> AI translates, classifies, extracts and summarises. It never decides eligibility, payment or record changes.</li>
<li><b>Identity data stays out of the model.</b> CNIC numbers are tokenised (salted SHA-256) and phone numbers, IBANs and emails are redacted before Claude sees any text.</li>
<li><b>Beneficiaries get templates, not free text.</b> Urdu first, English fallback, with case reference and helpline.</li>
<li><b>Money and records use maker-checker.</b> Re-issuing a payment or changing a household record needs two officers.</li>
<li><b>Complaints about staff and fraud are confidential</b> and go only to the relevant unit.</li>
</ul>
"""

WORKFLOWS = {
    "SPGIntakeTriage01": dict(
        purpose="Registers grievances from four channels, tokenises identity data, translates and classifies with Claude, and runs one lane per category. Each lane gathers evidence from the registry, payment ledger or biometric service and stops at an officer.",
        steps=["SMS short code, WhatsApp, web portal and field-office tablets (polled every 15 minutes) are normalised and merged.",
               "Kill switch <code>GRM_AUTOMATION_PAUSED</code>; then CNIC tokenisation and redaction of phone numbers, IBANs and emails; then a prompt-injection check that quarantines suspicious text.",
               "Claude Haiku translates (Urdu / Roman Urdu → English) and summarises; urgent cases (no food, medical need, threats) alert the district office at once.",
               "A case is opened in the GRM system and the beneficiary gets the case number by SMS (template workflow).",
               "Claude classifies into seven lanes: payment not received, biometric failure, unauthorised deduction, eligibility dispute, data update, staff complaint, other.",
               "Payment not received: beneficiary status and the last three payments are read from Oracle (<code>GRM_RO</code> views on the standby); a re-issue needs maker (district officer) and checker (payments) and then runs <code>GRM_PAY.PKG_REISSUE</code>.",
               "Unauthorised deduction: Claude extracts agent, place, amount and date; the fraud lead opens an investigation (confidential).",
               "Eligibility dispute: the household assessment is read from Oracle; Claude summarises it for the officer; the officer decides on a re-survey (<code>REGISTRY.PKG_RESURVEY</code>).",
               "Data update: Claude extracts the requested change; maker (district officer) and checker (registry supervisor) approve before <code>REGISTRY.PKG_HOUSEHOLD.APPLY_CHANGE</code> updates the record.",
               "Every lane ends in the case system, a template reply and an audit row."],
        n8n="n8n-01-intake-triage.png", n8n_caption="Grievance intake and triage in the n8n editor: intake and governance on the left, seven category lanes on the right."),
    "SPGBeneficiaryMsg": dict(
        purpose="The only path to beneficiaries. Renders approved Urdu or English templates with the case reference and helpline; in shadow mode every message is approved by the GRM desk.",
        steps=["Render a template by message type and language; no free text.",
               "<code>AUTONOMY_BENEFICIARY_MSG=auto</code> sends directly; otherwise the GRM desk approves in Slack.",
               "Sent by SMS / WhatsApp gateway; rejected messages go back to the desk; audit row for each message."],
        n8n="n8n-02-messaging.png"),
    "SPGPaymentRecon01": dict(
        purpose="After each payment cycle, matches disbursement instructions with partner-bank and branchless-banking settlements inside Exadata, explains the exceptions and gets finance sign-off.",
        steps=["Monthly on the 2nd at 02:00, one SQL statement on Exadata joins the closed cycle's instructions with bank settlements on transaction id: not settled, unexpected settlement, amount mismatch.",
               "Only the totals and up to 400 exceptions come back to n8n.",
               "Claude groups exceptions into patterns (by bank, district, agent) for the finance controller.",
               "The controller signs off in Slack; <code>GRM_PAY.PKG_RECON.FILE_REPORT</code> stores the report in Oracle, or it is returned. Audited."],
        n8n="n8n-03-payment-recon.png"),
    "SPGDonorReporting": dict(
        purpose="Quarterly results report for the financing partner, for example disbursement-linked indicators: grievances resolved within the service standard, payment success rate, share of women paid, digital payment share.",
        steps=["Five days after quarter end, three Oracle SQL queries on the standby compute GRM indicators, payment indicators and a district breakdown.",
               "Numbers are bundled; Claude drafts the narrative from the numbers only.",
               "The M&amp;E lead approves; <code>GRM_ME.PKG_RESULTS.STORE_REPORT</code> stores it in Oracle and the programme director is notified through the programme's SMTP server, or it is returned. Audited."],
        n8n="n8n-04-donor-reporting.png"),
    "SPGErrorHandler01": dict(purpose="Error workflow for the other four: Slack alert with execution link and an audit row. Failed intake items are re-queued for manual registration, so no grievance is lost."),
}

GOV = """
<table><tr><th>Control</th><th>How it is implemented</th></tr>
<tr><td>Kill switch</td><td><code>GRM_AUTOMATION_PAUSED</code>: intake routes to manual registration.</td></tr>
<tr><td>Identity data</td><td>CNIC tokenised with a salted hash (<code>CNIC_SALT</code>); phone, IBAN and email redacted before any model call.</td></tr>
<tr><td>Prompt injection</td><td>Pattern check before classification; suspicious grievances are quarantined for a person to read.</td></tr>
<tr><td>Decisions</td><td>Eligibility, payment re-issue and record changes are officer decisions; Claude only prepares evidence.</td></tr>
<tr><td>Maker-checker</td><td>Payment re-issue and household record changes need two officers in different channels.</td></tr>
<tr><td>Confidential lanes</td><td>Fraud and staff complaints go only to the fraud unit or the complaints cell.</td></tr>
<tr><td>Messaging</td><td>Approved templates only; GRM desk approval while <code>AUTONOMY_BENEFICIARY_MSG</code> is off.</td></tr>
<tr><td>Fail-closed gates</td><td>Every Slack approval has a time limit; timeout = not approved.</td></tr>
<tr><td>Database access</td><td>Read-only views on the Active Data Guard standby; writes only via PL/SQL packages; n8n's Oracle user has no table grants; bind variables only.</td></tr>
<tr><td>Data residency</td><td>Registry, payments, cases and reports stay on-premise in Oracle on Exadata; no cloud storage.</td></tr>
<tr><td>Audit</td><td>Every path, including hand-offs to people, writes <code>GRM_AUDIT.AUDIT_LOG</code> in Oracle; error workflow on all flows.</td></tr></table>
"""

AFTER = """
<h2 class="pb">Rollout</h2>
<table><tr><th>Phase</th><th>What runs</th><th>Exit criterion</th></tr>
<tr><td>1. Shadow, one district</td><td>Classification and summaries alongside the current process; nothing sent</td><td>Officers agree with the category ≥ 90%</td></tr>
<tr><td>2. Assisted, one district</td><td>Live cases; every message and change gated</td><td>Acknowledgement within 1 hour; no wrong messages</td></tr>
<tr><td>3. Scale by region</td><td>Templates auto-send (<code>AUTONOMY_BENEFICIARY_MSG=auto</code>); decisions stay gated</td><td>GRM indicator on track for the financing agreement</td></tr></table>
<h2>Deployment and data protection</h2>
<p>Self-hosted n8n (queue mode) inside the programme's network, connected to the on-premise Oracle Database on Exadata through n8n's Oracle
Database credential (primary for PL/SQL writes, Active Data Guard standby for reads). Claude through the Anthropic API with only redacted,
tokenised text via the outbound proxy. Other endpoints: <code>CASE_API_URL</code>, <code>BIOMETRIC_API_URL</code>, <code>SMS_GW_URL</code>; mail via <code>GRM_MAIL_FROM</code> on the programme SMTP server. Data-sharing and retention follow the programme's data protection rules and the
financing partner's environmental and social framework requirements for grievance mechanisms.</p>
"""

if __name__ == "__main__":
    build(dict(
        title="Social Protection GRM Autopilot", kicker="AI transformation blueprint · BISP · n8n + Claude · on-premise Oracle on Exadata",
        subtitle="Grievance redress, beneficiary messaging in Urdu, payment reconciliation and donor results reporting, with officers deciding every case.",
        disclaimer="AI transformation blueprint for BISP by Kamran Qadir, who was Software Development Consultant on the Benazir Income Support Programme (BISP) platform, 2012–2016: the grievance, payment and reporting processes he worked on, re-designed with AI agents, n8n and human approval gates. Independent work; it contains no beneficiary data.",
        out=ROOT / "docs" / "Social-Protection-GRM-Autopilot-Design.html", images="images",
        wf_paths=sorted((ROOT / "workflows").glob("*.json")), systems=SYSTEMS,
        triggers={"SPGIntakeTriage01": "SMS, WhatsApp, portal webhooks; tablets every 15 min", "SPGBeneficiaryMsg": "Called by other workflows",
                  "SPGPaymentRecon01": "Monthly, 2nd 02:00", "SPGDonorReporting": "Quarter end + 5 days", "SPGErrorHandler01": "Any workflow error"},
        sections_before=BEFORE, workflows=WORKFLOWS, governance=GOV, sections_after=AFTER))
