"""Social Protection Grievance Redress & Payment Assurance Autopilot: generate the n8n workflows.

Context: national cash-transfer programmes such as BISP (Pakistan), financed with
World Bank support. Illustrative design, not an official system of any programme.
python tools/build_workflows.py -> workflows/*.json
"""

from pathlib import Path

from n8nkit import MODEL_FAST, Flow, redact_js, write

ROOT = Path(__file__).resolve().parent.parent
TAG = "Social Protection GRM Autopilot"
ID = {"intake": "SPGIntakeTriage01", "reply": "SPGBeneficiaryMsg", "recon": "SPGPaymentRecon01", "dli": "SPGDonorReporting",
      "err": "SPGErrorHandler01"}
REG = "={{ $env.REGISTRY_API_URL || 'https://registry.example.gov/api' }}"      # beneficiary registry (NSER-style)
PAY = "={{ $env.PAYMENTS_API_URL || 'https://payments.example.gov/api' }}"      # payment ledger / disbursement
CMS = "={{ $env.CASE_API_URL || 'https://grm.example.gov/api' }}"               # grievance case management
BIO = "={{ $env.BIOMETRIC_API_URL || 'https://idverify.example.gov/api' }}"     # identity verification status
SMS = "={{ $env.SMS_GW_URL || 'https://sms.example.gov/api' }}"
PII = [[r"\b\d{5}-?\d{7}-?\d\b", "g", "[CNIC]"], [r"\b(?:\+?92|0)3\d{2}[- ]?\d{7}\b", "g", "[MOBILE]"],
       [r"\bPK\d{2}[A-Z]{4}\d{16}\b", "gi", "[IBAN]"], [r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", "gi", "[EMAIL]"]]
CASE = "$('Tokenise + redact').item.json"


def F(key, name):
    return Flow(ID[key], f"Social Protection GRM: {name}", TAG, None if key == "err" else ID["err"])


# ---------------------------------------------------------------- 1. intake & triage (multi-channel, bilingual)
def intake():
    f = F("intake", "1 Grievance Intake & Triage")
    f.note("About", "## Grievance intake & triage\nGrievances arrive by SMS short code, WhatsApp, the web portal and field-office tablets, mostly in Urdu or Roman Urdu. Identifiers are tokenised before anything else; Claude translates and classifies; each category has its own lane. Officers decide every eligibility, payment and record change; automation prepares the evidence.", (-200, -620), 820, 200)
    f.note("Governance", "### Do-no-harm rules\n- **No automated denial or reduction of any benefit.** AI never decides eligibility.\n- **Maker-checker** for payment re-issue and record changes.\n- CNIC tokenised (hash) before models, logs and Slack; mobile/IBAN redacted.\n- **Fraud and staff complaints are confidential**: complainant identity never leaves the case system.\n- Kill switch GRM_AUTOMATION_PAUSED; injection quarantine; audit of every step and approver.", (700, -620), 760, 230, 7)
    f.webhook("SMS short code", (0, -120), "grm/sms")
    f.webhook("WhatsApp", (0, 80), "grm/whatsapp")
    f.webhook("Web portal", (0, 280), "grm/portal")
    f.schedule("Field-office tablets (15 min)", (0, 480), "*/15 * * * *")
    f.http("Field app: new forms", (220, 480), "GET", CMS + "/field-forms", query={"status": "submitted"})
    f.set("Normalise SMS", (220, -120), {"channel": "sms", "contact": "={{ $json.body.from }}", "cnic_raw": "={{ ($json.body.text.match(/\\d{5}-?\\d{7}-?\\d/) || [''])[0] }}", "text": "={{ $json.body.text }}", "district": ""})
    f.set("Normalise WhatsApp", (220, 80), {"channel": "whatsapp", "contact": "={{ $json.body.wa_id }}", "cnic_raw": "={{ $json.body.cnic || '' }}", "text": "={{ $json.body.message }}", "district": "={{ $json.body.district || '' }}"})
    f.set("Normalise portal", (220, 280), {"channel": "portal", "contact": "={{ $json.body.mobile }}", "cnic_raw": "={{ $json.body.cnic }}", "text": "={{ $json.body.description }}", "district": "={{ $json.body.district }}"})
    f.set("Normalise field form", (440, 480), {"channel": "field", "contact": "={{ $json.mobile }}", "cnic_raw": "={{ $json.cnic }}", "text": "={{ $json.grievance_text }}", "district": "={{ $json.district }}"})
    f.merge("Merge channels", (680, 180), 4)
    f.kill_switch("Kill switch: GRM paused?", (900, 180), "GRM_AUTOMATION_PAUSED")
    f.slack("Slack: manual intake", (1120, -20), "#grm-intake", "=:pause_button: Automation paused. New {{ $json.channel }} grievance from district {{ $json.district || 'unknown' }}; please register manually.")
    f.code("Tokenise + redact", (1120, 180), redact_js(PII).replace("return { json: { ...j,", "const crypto = require('crypto');\n  const token = j.cnic_raw ? crypto.createHash('sha256').update(String(j.cnic_raw).replace(/-/g, '') + ($env.CNIC_SALT || 'demo-salt')).digest('hex').slice(0, 24) : null;\n  const contact_token = j.contact ? crypto.createHash('sha256').update(String(j.contact) + ($env.CNIC_SALT || 'demo-salt')).digest('hex').slice(0, 24) : null;\n  return { json: { channel: j.channel, district: j.district, beneficiary_token: token, contact_token, reply_contact: j.contact, case_ref: 'GRM-' + Date.now().toString(36).toUpperCase(),"))
    f.if_("Injection suspected?", (1340, 180), "={{ $json.injection_suspected }}")
    f.slack("Slack: quarantined", (1560, -20), "#grm-intake", "=:shield: Grievance {{ $json.case_ref }} held for a GRM officer (unusual content). No automated action.")
    f.http("CMS: register case", (1560, 180), "POST", CMS + "/cases",
           body="={{ JSON.stringify({ case_ref: $json.case_ref, channel: $json.channel, district: $json.district, beneficiary_token: $json.beneficiary_token, text_redacted: $json.text_redacted }) }}")
    f.extractor("Translate + summarise (Claude Haiku)", (1780, 180), "={{ " + CASE + ".text_redacted }}",
                {"language": "ur-Latn", "english": "I did not receive my last instalment and the agent kept 2000 rupees", "reply_language": "ur", "urgency": "high"},
                "The text is a grievance to a national cash-transfer programme, often in Urdu or Roman Urdu. Translate it to English faithfully (do not add facts). language: ur, ur-Latn, en, sd, ps or other. reply_language: ur unless they wrote in English. urgency: high if hunger, medical emergency, violence or exploitation is mentioned.")
    f.claude("Claude Haiku (translate)", (1780, 400), MODEL_FAST)
    f.sub("Claude Haiku (translate)", "Translate + summarise (Claude Haiku)", "ai_languageModel")
    f.classifier("Classify grievance", (2020, 180), "={{ $json.output.english }}",
                 [("payment_not_received", "Instalment not received, partially received or delayed"),
                  ("biometric_failure", "Fingerprint / identity verification failed at the payment point"),
                  ("unauthorised_deduction", "Agent, retailer or anyone took money, demanded a fee or a bribe"),
                  ("eligibility_dispute", "Not enrolled, removed from the programme, or disputes the poverty score"),
                  ("data_update", "Change of mobile number, address, family members or nominee"),
                  ("staff_complaint", "Misconduct, harassment or rudeness by programme staff or partners"),
                  ("other", "Information request or anything else")],
                 "Route a grievance for a social protection programme. If money was taken or a fee demanded, choose unauthorised_deduction even if a payment was also delayed. If staff misconduct is described, choose staff_complaint.")
    f.claude("Claude Haiku (router)", (2020, 400), MODEL_FAST)
    f.sub("Claude Haiku (router)", "Classify grievance", "ai_languageModel")
    f.if_("Urgent welfare risk?", (1780, -60), "={{ $('Translate + summarise (Claude Haiku)').item.json.output.urgency === 'high' }}")
    f.slack("Slack: #grm-urgent (welfare)", (2020, -200), "#grm-urgent", "=:sos: Urgent welfare case {{ " + CASE + ".case_ref }} (district {{ " + CASE + ".district }}). Officer to call back today.")
    X = 2340

    # A payment not received
    f.note("Lane A", "### A. Payment not received\nLedger lookup by token. Failed or returned payments are re-issued only after maker (district officer) and checker (payments supervisor) approve.", (X, -900), 520, 140, 4)
    f.http("Registry: beneficiary status", (X, -720), "GET", REG + "/beneficiaries/{{ " + CASE + ".beneficiary_token }}")
    f.http("Ledger: last 3 payments", (X + 230, -720), "GET", PAY + "/payments", query={"beneficiary": "={{ " + CASE + ".beneficiary_token }}", "limit": "3"})
    f.code("Payment status (rules)", (X + 460, -720), """const p = ($json.payments || [])[0] || {}; const ben = $('Registry: beneficiary status').item.json;
const status = !ben.active ? 'not_active' : !p.id ? 'no_record' : p.status;   // paid | pending | failed | returned
return [{ json: { case_ref: $('Tokenise + redact').item.json.case_ref, status, amount: p.amount, cycle: p.cycle, paid_at: p.paid_at, channel: p.channel, reason: p.failure_reason || null,
  audit: { status } } }];""")
    f.if_("Failed or returned?", (X + 690, -720), "={{ ['failed','returned'].includes($json.status) }}")
    mi, ci = f.maker_checker("Re-issue payment", (X + 920, -860), "#grm-district-officers", "#grm-payments",
                             "=*Re-issue request* {{ $json.case_ref }}: cycle {{ $json.cycle }}, PKR {{ $json.amount }}, reason {{ $json.reason }}. Beneficiary token {{ $('Tokenise + redact').item.json.beneficiary_token.slice(0,8) }}…")
    f.http("Payments: queue re-issue", (X + 1840, -960), "POST", PAY + "/reissues", body="={{ JSON.stringify({ case_ref: $('Payment status (rules)').item.json.case_ref, cycle: $('Payment status (rules)').item.json.cycle, approvals: ['district-officer','payments-supervisor'] }) }}")
    f.set("Reply: re-issue queued", (X + 2070, -960), {"template": "reissue_queued", "case_ref": "={{ $('Payment status (rules)').item.json.case_ref }}"}, keep=False)
    f.set("Reply: officer will call", (X + 2070, -780), {"template": "officer_followup", "case_ref": "={{ $('Payment status (rules)').item.json.case_ref }}"})
    f.set("Reply: payment status", (X + 920, -580), {"template": "={{ 'status_' + $json.status }}", "case_ref": "={{ $json.case_ref }}", "amount": "={{ $json.amount }}", "paid_at": "={{ $json.paid_at }}"})

    # B biometric failure
    f.note("Lane B", "### B. Biometric failure\nCheck verification attempts; offer an alternative verification appointment (never a cancellation).", (X, -460), 520, 110, 5)
    f.http("ID verification: attempts", (X, -320), "GET", BIO + "/attempts/{{ " + CASE + ".beneficiary_token }}")
    f.http("Book alternate verification", (X + 230, -320), "POST", CMS + "/appointments", body="={{ JSON.stringify({ case_ref: $('Tokenise + redact').item.json.case_ref, district: $('Tokenise + redact').item.json.district, type: 'alternate_verification' }) }}")
    f.set("Reply: appointment", (X + 460, -320), {"template": "appointment_booked", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}", "when": "={{ $json.slot }}", "where": "={{ $json.location }}"})

    # C unauthorised deduction (fraud)
    f.note("Lane C", "### C. Unauthorised deduction (fraud)\nConfidential: case to the fraud unit with the evidence; complainant identity stays in the case system. Investigation opens after the fraud lead approves.", (X, -120), 560, 130, 3)
    f.extractor("Extract fraud details", (X, 40), "={{ $('Translate + summarise (Claude Haiku)').item.json.output.english }}",
                {"amount_taken": 2000, "who": "payment agent at retail outlet", "where": "Tehsil market", "when": "last instalment", "others_affected": True},
                "Extract the details of an alleged deduction from a cash-transfer payment. Only what is stated; leave unknown fields empty.")
    f.claude("Claude Opus (fraud)", (X, 260))
    f.sub("Claude Opus (fraud)", "Extract fraud details", "ai_languageModel")
    ga, gi = f.gate("Gate: fraud lead opens investigation", (X + 230, 40), "#grm-fraud-unit",
                    "=*Alleged deduction* {{ " + CASE + ".case_ref }} (district {{ " + CASE + ".district }}): PKR {{ $json.output.amount_taken }} by {{ $json.output.who }}. Open investigation?", hours=24)
    f.http("CMS: open investigation", (X + 690, -20), "POST", CMS + "/investigations", body="={{ JSON.stringify({ case_ref: $('Tokenise + redact').item.json.case_ref, details: $('Extract fraud details').item.json.output, confidential: true }) }}")
    f.set("Reply: complaint registered", (X + 920, 40), {"template": "fraud_registered", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}"})

    # D eligibility dispute
    f.note("Lane D", "### D. Eligibility dispute\nAI only summarises. An eligibility officer decides whether to schedule a re-survey; nobody is removed or added automatically.", (X, 380), 540, 120, 6)
    f.http("Registry: survey + score band", (X, 520), "GET", REG + "/beneficiaries/{{ " + CASE + ".beneficiary_token }}/assessment")
    f.llm("Summarise for officer", (X + 230, 520), "=Summarise this eligibility grievance for an eligibility officer in 5 bullet points: what the person says, survey date, score band versus threshold, household changes mentioned, and what evidence a re-survey would need. Do not recommend a decision.\nGrievance: {{ $('Translate + summarise (Claude Haiku)').item.json.output.english }}\nRecord: {{ JSON.stringify({ survey_date: $json.survey_date, band: $json.score_band, threshold_band: $json.threshold_band }) }}")
    f.claude("Claude Opus (eligibility)", (X + 230, 740))
    f.sub("Claude Opus (eligibility)", "Summarise for officer", "ai_languageModel")
    ga2, gi2 = f.gate("Gate: eligibility officer decides re-survey", (X + 460, 520), "#grm-eligibility", "=*Eligibility review* {{ " + CASE + ".case_ref }}\n{{ $json.text }}\nApprove = schedule household re-survey. Reject = explain the current decision (no change).", hours=72)
    f.http("Registry: schedule re-survey", (X + 920, 460), "POST", REG + "/resurveys", body="={{ JSON.stringify({ case_ref: $('Tokenise + redact').item.json.case_ref, district: $('Tokenise + redact').item.json.district }) }}")
    f.set("Reply: re-survey scheduled", (X + 1150, 460), {"template": "resurvey_scheduled", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}"})
    f.set("Reply: decision explained by officer", (X + 1150, 620), {"template": "officer_followup", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}"})

    # E data update
    f.note("Lane E", "### E. Data update\nClaude extracts the requested change; two officers approve before the registry is written.", (X, 880), 500, 110, 2)
    f.extractor("Extract requested change", (X, 1020), "={{ $('Translate + summarise (Claude Haiku)').item.json.output.english }}",
                {"field": "mobile_number", "new_value": "[MOBILE]", "reason": "old SIM lost"}, "Extract the single data change requested. field is one of mobile_number, address, nominee, family_member_add, family_member_remove, other. Never invent values; values may be redacted placeholders.")
    f.claude("Claude Opus (data change)", (X, 1240))
    f.sub("Claude Opus (data change)", "Extract requested change", "ai_languageModel")
    mi2, ci2 = f.maker_checker("Record change", (X + 230, 1020), "#grm-district-officers", "#grm-registry-supervisors",
                               "=*Record change* {{ " + CASE + ".case_ref }}: {{ $json.output.field }} (reason: {{ $json.output.reason }}). Verify with the beneficiary in person or by call-back before approving.", hours=72)
    f.http("Registry: apply change", (X + 1150, 920), "PATCH", REG + "/beneficiaries/{{ $('Tokenise + redact').item.json.beneficiary_token }}", body="={{ JSON.stringify({ change: $('Extract requested change').item.json.output, case_ref: $('Tokenise + redact').item.json.case_ref, approvals: 2 }) }}")
    f.set("Reply: record updated", (X + 1380, 920), {"template": "record_updated", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}"})

    # F staff complaint, G other
    f.http("CMS: confidential staff case", (X, 1440), "POST", CMS + "/oversight-cases", body="={{ JSON.stringify({ case_ref: $('Tokenise + redact').item.json.case_ref, district: $('Tokenise + redact').item.json.district, confidential: true }) }}")
    f.slack("Slack: #grm-oversight", (X + 230, 1440), "#grm-oversight", "=:lock: Confidential staff complaint {{ " + CASE + ".case_ref }} (district {{ " + CASE + ".district }}). Details in the case system only.")
    f.set("Reply: complaint received", (X + 460, 1440), {"template": "complaint_received", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}"})
    f.set("Reply: information", (X, 1620), {"template": "general_info", "case_ref": "={{ $('Tokenise + redact').item.json.case_ref }}"})

    f.node("Collect replies", "n8n-nodes-base.noOp", 1, (X + 2300, 300), {})
    f.run_sub("Run: send beneficiary message", (X + 2520, 300), ID["reply"])
    f.audit("Audit: grievance routed", (X + 2740, 300), "grievance_routed")

    # wiring
    f.chain("SMS short code", "Normalise SMS")
    f.chain("WhatsApp", "Normalise WhatsApp")
    f.chain("Web portal", "Normalise portal")
    f.chain("Field-office tablets (15 min)", "Field app: new forms", "Normalise field form")
    for i, n in enumerate(["Normalise SMS", "Normalise WhatsApp", "Normalise portal", "Normalise field form"]):
        f.link(n, "Merge channels", 0, "main", i)
    f.chain("Merge channels", "Kill switch: GRM paused?")
    f.link("Kill switch: GRM paused?", "Slack: manual intake", 0)
    f.link("Kill switch: GRM paused?", "Tokenise + redact", 1)
    f.chain("Tokenise + redact", "Injection suspected?")
    f.link("Injection suspected?", "Slack: quarantined", 0)
    f.link("Injection suspected?", "CMS: register case", 1)
    f.chain("CMS: register case", "Translate + summarise (Claude Haiku)")
    f.link("Translate + summarise (Claude Haiku)", "Urgent welfare risk?")
    f.link("Urgent welfare risk?", "Slack: #grm-urgent (welfare)", 0)
    f.link("Translate + summarise (Claude Haiku)", "Classify grievance")
    lanes = ["Registry: beneficiary status", "ID verification: attempts", "Extract fraud details", "Registry: survey + score band",
             "Extract requested change", "CMS: confidential staff case", "Reply: information"]
    for i, n in enumerate(lanes):
        f.link("Classify grievance", n, i)
    f.chain("Registry: beneficiary status", "Ledger: last 3 payments", "Payment status (rules)", "Failed or returned?")
    f.link("Failed or returned?", "Re-issue payment (maker)", 0)
    f.link("Failed or returned?", "Reply: payment status", 1)
    f.link(ci, "Payments: queue re-issue", 0)
    f.link(ci, "Reply: officer will call", 1)
    f.link(mi, "Reply: officer will call", 1)
    f.chain("Payments: queue re-issue", "Reply: re-issue queued")
    f.chain("ID verification: attempts", "Book alternate verification", "Reply: appointment")
    f.link("Extract fraud details", ga)
    f.link(gi, "CMS: open investigation", 0)
    f.link(gi, "Reply: complaint registered", 1)
    f.chain("CMS: open investigation", "Reply: complaint registered")
    f.chain("Registry: survey + score band", "Summarise for officer", ga2)
    f.link(gi2, "Registry: schedule re-survey", 0)
    f.link(gi2, "Reply: decision explained by officer", 1)
    f.chain("Registry: schedule re-survey", "Reply: re-survey scheduled")
    f.link("Extract requested change", "Record change (maker)")
    f.link(ci2, "Registry: apply change", 0)
    f.link(ci2, "Reply: decision explained by officer", 1)
    f.link(mi2, "Reply: decision explained by officer", 1)
    f.chain("Registry: apply change", "Reply: record updated")
    f.chain("CMS: confidential staff case", "Slack: #grm-oversight", "Reply: complaint received")
    for n in ["Reply: re-issue queued", "Reply: officer will call", "Reply: payment status", "Reply: appointment", "Reply: complaint registered",
              "Reply: re-survey scheduled", "Reply: decision explained by officer", "Reply: record updated", "Reply: complaint received", "Reply: information"]:
        f.link(n, "Collect replies")
    f.chain("Collect replies", "Run: send beneficiary message", "Audit: grievance routed")
    return f


# ---------------------------------------------------------------- 2. beneficiary messaging (templates, Urdu-first)
def reply():
    f = F("reply", "2 Beneficiary Messaging (Urdu / English)")
    f.note("About", "## Beneficiary messaging\nOnly pre-approved templates (Urdu first, English fallback) reach beneficiaries: short, plain-language, with the case reference and a helpline. Free text never goes out. During shadow mode every message is approved by the GRM desk.", (-200, -460), 720, 170)
    f.sub_trigger("When called", (0, 0))
    f.code("Render template", (230, 0), """// Approved templates only; {placeholders} filled from case data. Urdu first.
const T = {
  status_paid: { ur: 'آپ کی قسط {amount} روپے {paid_at} کو ادا ہو چکی ہے۔ حوالہ: {case_ref}۔ مدد: 0800-XXXXX', en: 'Your instalment of PKR {amount} was paid on {paid_at}. Ref {case_ref}. Help: 0800-XXXXX' },
  status_pending: { ur: 'آپ کی قسط زیرِ عمل ہے۔ حوالہ: {case_ref}', en: 'Your instalment is being processed. Ref {case_ref}.' },
  reissue_queued: { ur: 'آپ کی رقم دوبارہ جاری کی جا رہی ہے۔ حوالہ: {case_ref}', en: 'Your payment is being re-issued. Ref {case_ref}.' },
  appointment_booked: { ur: 'تصدیق کے لیے {when} کو {where} تشریف لائیں۔ حوالہ: {case_ref}', en: 'Please visit {where} on {when} for verification. Ref {case_ref}.' },
  fraud_registered: { ur: 'آپ کی شکایت درج ہو گئی ہے اور خفیہ رکھی جائے گی۔ کسی کو فیس نہ دیں۔ حوالہ: {case_ref}', en: 'Your complaint is registered and kept confidential. Never pay anyone a fee. Ref {case_ref}.' },
  resurvey_scheduled: { ur: 'آپ کے گھرانے کا دوبارہ سروے طے کر دیا گیا ہے۔ حوالہ: {case_ref}', en: 'A household re-survey has been scheduled. Ref {case_ref}.' },
  record_updated: { ur: 'آپ کا ریکارڈ اپڈیٹ ہو گیا ہے۔ حوالہ: {case_ref}', en: 'Your record has been updated. Ref {case_ref}.' },
  officer_followup: { ur: 'ہمارا افسر جلد آپ سے رابطہ کرے گا۔ حوالہ: {case_ref}', en: 'An officer will contact you soon. Ref {case_ref}.' },
  complaint_received: { ur: 'آپ کی شکایت موصول ہو گئی ہے اور خفیہ رکھی جائے گی۔ حوالہ: {case_ref}', en: 'Your complaint has been received and will be kept confidential. Ref {case_ref}.' },
  general_info: { ur: 'آپ کا پیغام موصول ہو گیا۔ حوالہ: {case_ref}۔ مدد: 0800-XXXXX', en: 'We received your message. Ref {case_ref}. Help: 0800-XXXXX' },
};
const j = $json, t = T[j.template] || T.officer_followup;
const fill = s => s.replace(/\\{(\\w+)\\}/g, (_, k) => j[k] ?? '');
return [{ json: { ...j, text_ur: fill(t.ur), text_en: fill(t.en), audit: { template: j.template } } }];""")
    f.autonomy("Messaging autonomy = auto?", (460, 0), "AUTONOMY_BENEFICIARY_MSG")
    ga, gi = f.gate("Gate: GRM desk approves message", (690, 160), "#grm-desk", "=Message for {{ $json.case_ref }} ({{ $json.template }}):\n>{{ $json.text_ur }}\n>{{ $json.text_en }}", hours=4)
    f.http("SMS / WhatsApp: send", (1150, 0), "POST", SMS + "/send", body="={{ JSON.stringify({ to: $('When called').item.json.reply_contact, text: $('Render template').item.json.text_ur, fallback_text: $('Render template').item.json.text_en, ref: $('Render template').item.json.case_ref }) }}")
    f.slack("Slack: desk calls beneficiary", (1150, 320), "#grm-desk", "=:telephone_receiver: Message for {{ $('Render template').item.json.case_ref }} not approved; please call the beneficiary.")
    f.audit("Audit: message", (1380, 0), "beneficiary_message")
    f.chain("When called", "Render template", "Messaging autonomy = auto?")
    f.link("Messaging autonomy = auto?", "SMS / WhatsApp: send", 0)
    f.link("Messaging autonomy = auto?", ga, 1)
    f.link(gi, "SMS / WhatsApp: send", 0)
    f.link(gi, "Slack: desk calls beneficiary", 1)
    f.link("SMS / WhatsApp: send", "Audit: message")
    return f


# ---------------------------------------------------------------- 3. payment reconciliation
def recon():
    f = F("recon", "3 Monthly Payment Reconciliation")
    f.note("About", "## Payment reconciliation\nAfter each payment cycle: disbursement instructions are matched to bank and branchless-banking settlements by transaction id and amount. Code finds the exceptions; Claude groups them into explainable patterns; the finance controller signs off the report before it is filed.", (-200, -460), 760, 170)
    f.schedule("Cycle close (monthly, 2nd 02:00)", (0, 0), "0 2 2 * *")
    f.http("Payments: disbursement file", (230, -120), "GET", PAY + "/cycles/latest/instructions")
    f.http("Partner banks: settlements", (230, 120), "GET", PAY + "/cycles/latest/settlements")
    f.merge("Both datasets", (460, 0))
    f.code("Reconcile (exact match)", (690, 0), """const ins = $('Payments: disbursement file').item.json.items || [], set = $('Partner banks: settlements').item.json.items || [];
const byTx = new Map(set.map(s => [s.txn_id, s])); const ex = []; let matched = 0, amt = 0;
for (const i of ins) { const s = byTx.get(i.txn_id);
  if (!s) ex.push({ type: 'not_settled', txn_id: i.txn_id, partner: i.partner, district: i.district, amount: i.amount });
  else if (Math.abs(s.amount - i.amount) > 0) ex.push({ type: 'amount_mismatch', txn_id: i.txn_id, partner: i.partner, district: i.district, expected: i.amount, settled: s.amount });
  else { matched++; amt += i.amount; } byTx.delete(i.txn_id); }
for (const s of byTx.values()) ex.push({ type: 'unexpected_settlement', txn_id: s.txn_id, partner: s.partner, amount: s.amount });
return [{ json: { cycle: $('Payments: disbursement file').item.json.cycle, instructions: ins.length, matched, matched_amount: amt, exceptions: ex, exception_count: ex.length,
  match_rate: ins.length ? +(100 * matched / ins.length).toFixed(2) : 0 } }];""")
    f.if_("Exceptions?", (920, 0), "={{ $json.exception_count > 0 }}")
    f.llm("Explain exception patterns", (1150, -120), "=Group these payment reconciliation exceptions into patterns (by partner, district, type), estimate the amount in each, and list likely operational causes to check. Facts only from the data; do not accuse anyone.\n{{ JSON.stringify($json.exceptions.slice(0, 400)) }}")
    f.claude("Claude Opus (recon)", (1150, 100))
    f.sub("Claude Opus (recon)", "Explain exception patterns", "ai_languageModel")
    ga, gi = f.gate("Gate: finance controller signs off", (1380, -120), "#grm-finance", "=*Cycle {{ $('Reconcile (exact match)').item.json.cycle }} reconciliation*: match rate {{ $('Reconcile (exact match)').item.json.match_rate }}%, {{ $('Reconcile (exact match)').item.json.exception_count }} exceptions.\n{{ $json.text }}", hours=48)
    f.node("Sheets: reconciliation report", "n8n-nodes-base.googleSheets", 4.7, (1840, -200), {"operation": "append", "documentId": {"__rl": True, "mode": "id", "value": "={{ $env.RECON_SHEET_ID }}"},
                                                                                             "sheetName": {"__rl": True, "mode": "name", "value": "Cycles"}, "columns": {"mappingMode": "autoMapInputData", "value": {}}, "options": {}})
    f.slack("Slack: recon returned", (1840, -20), "#grm-finance", "=:pencil2: Reconciliation report returned for review.")
    f.slack("Slack: clean cycle", (1150, 260), "#grm-finance", "=:white_check_mark: Cycle {{ $json.cycle }} fully reconciled ({{ $json.matched }} payments).")
    f.audit("Audit: reconciliation", (2060, 0), "reconciliation")
    f.link("Cycle close (monthly, 2nd 02:00)", "Payments: disbursement file")
    f.link("Cycle close (monthly, 2nd 02:00)", "Partner banks: settlements")
    f.link("Payments: disbursement file", "Both datasets", 0, "main", 0)
    f.link("Partner banks: settlements", "Both datasets", 0, "main", 1)
    f.chain("Both datasets", "Reconcile (exact match)", "Exceptions?")
    f.link("Exceptions?", "Explain exception patterns", 0)
    f.link("Exceptions?", "Slack: clean cycle", 1)
    f.link("Explain exception patterns", ga)
    f.link(gi, "Sheets: reconciliation report", 0)
    f.link(gi, "Slack: recon returned", 1)
    f.link("Sheets: reconciliation report", "Audit: reconciliation")
    f.link("Slack: clean cycle", "Audit: reconciliation")
    return f


# ---------------------------------------------------------------- 4. donor reporting (DLIs)
def dli():
    f = F("dli", "4 Donor Results Reporting (DLIs)")
    f.note("About", "## Donor results reporting\nQuarterly results for the financing partner (for example World Bank disbursement-linked indicators): grievances resolved within the service standard, payment success rate, share of women beneficiaries paid, digital payment share. Numbers come from SQL; Claude drafts the narrative; the M&E lead approves before anything is sent.", (-200, -460), 780, 180)
    f.schedule("Quarter end (+5 days)", (0, 0), "0 6 5 1,4,7,10 *")
    f.pg("GRM indicators", (230, -160), "SELECT count(*) FILTER (WHERE resolved_at - created_at <= interval '15 days') * 100.0 / NULLIF(count(*),0) AS pct_resolved_15d, count(*) AS grievances, count(*) FILTER (WHERE category = 'unauthorised_deduction') AS fraud_reports FROM cases WHERE created_at >= date_trunc('quarter', now()) - interval '3 months' AND created_at < date_trunc('quarter', now())")
    f.pg("Payment indicators", (230, 0), "SELECT sum(paid)*100.0/NULLIF(sum(due),0) AS payment_success_pct, sum(paid) FILTER (WHERE gender='F')*100.0/NULLIF(sum(paid),0) AS pct_paid_to_women, sum(paid) FILTER (WHERE channel <> 'cash')*100.0/NULLIF(sum(paid),0) AS digital_share_pct FROM payment_cycle_summary WHERE cycle_end >= date_trunc('quarter', now()) - interval '3 months' AND cycle_end < date_trunc('quarter', now())")
    f.pg("District breakdown", (230, 160), "SELECT district, count(*) AS grievances, avg(extract(day FROM resolved_at - created_at)) AS avg_days FROM cases WHERE created_at >= date_trunc('quarter', now()) - interval '3 months' GROUP BY district ORDER BY grievances DESC LIMIT 20")
    f.merge("Combine", (460, 0), 3)
    f.node("Bundle", "n8n-nodes-base.aggregate", 1, (690, 0), {"aggregate": "aggregateAllItemData", "destinationFieldName": "data", "options": {}})
    f.llm("Draft results narrative", (920, 0), "=Draft the quarterly results section for a social protection programme's report to its financing partner: indicator table, progress against targets (targets: grievances resolved within 15 days ≥ 85%, payment success ≥ 98%), equity (women paid), and district outliers with actions. Use only these numbers; mark any missing value as 'not available'.\n{{ JSON.stringify($json.data) }}")
    f.claude("Claude Opus (reporting)", (920, 220))
    f.sub("Claude Opus (reporting)", "Draft results narrative", "ai_languageModel")
    ga, gi = f.gate("Gate: M&E lead approves report", (1150, 0), "#grm-me", "=*Quarterly results draft* ready for review (numbers from SQL, narrative by Claude).", hours=72)
    f.node("Drive: file report", "n8n-nodes-base.googleDrive", 3, (1610, -100), {"name": "=GRM-results-{{ $now.toFormat('yyyy-QQ') }}", "driveId": {"__rl": True, "mode": "list", "value": "My Drive"},
                                                                               "folderId": {"__rl": True, "mode": "id", "value": "={{ $env.REPORTS_FOLDER_ID || 'root' }}"}, "options": {}})
    f.gmail_send("Email: programme director", (1840, -100), "={{ $env.PROGRAMME_DIRECTOR_EMAIL }}", "=Quarterly results report (approved by M&E)", "=The approved quarterly results report is filed: {{ $json.webViewLink }}. Forward to the financing partner after your review.")
    f.slack("Slack: report returned", (1610, 120), "#grm-me", "=:pencil2: Results draft returned for edits.")
    f.audit("Audit: donor report", (2060, 0), "donor_report")
    for i, n in enumerate(["GRM indicators", "Payment indicators", "District breakdown"]):
        f.link("Quarter end (+5 days)", n)
        f.link(n, "Combine", 0, "main", i)
    f.chain("Combine", "Bundle", "Draft results narrative", ga)
    f.link(gi, "Drive: file report", 0)
    f.link(gi, "Slack: report returned", 1)
    f.chain("Drive: file report", "Email: programme director", "Audit: donor report")
    return f


def err():
    f = F("err", "5 Error Handler")
    f.note("About", "## Error handler\nAny failure is posted to #grm-automation with an execution link and audited. Grievances are never dropped: failed intake items are re-queued for manual registration.", (-200, -300), 600, 150)
    f.node("On workflow error", "n8n-nodes-base.errorTrigger", 1, (0, 0), {})
    f.code("Format alert", (240, 0), "const e=$json; return [{json:{workflow:e.workflow?.name,node:e.execution?.lastNodeExecuted,message:(e.execution?.error?.message||'Unknown').slice(0,500),url:e.execution?.url,case_ref:e.execution?.id,audit:{error:e.execution?.error?.message}}}];")
    f.slack("Slack: #grm-automation", (480, -100), "#grm-automation", "=:x: *{{ $json.workflow }}* failed at *{{ $json.node }}*: {{ $json.message }}\nRegister any affected grievance manually.\n<{{ $json.url }}|Open execution>")
    f.audit("Audit: error", (480, 100), "error")
    f.chain("On workflow error", "Format alert")
    f.link("Format alert", "Slack: #grm-automation")
    f.link("Format alert", "Audit: error")
    return f


if __name__ == "__main__":
    write([intake(), reply(), recon(), dli(), err()], ROOT / "workflows")
