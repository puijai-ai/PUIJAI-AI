# PUIJAI — Thai Mental-Health Risk Annotation Guidelines & Ethics Protocol

> **Document Status:** `DRAFT — PHASE 1 RESEARCH DELIVERABLE (AI-03 Gemini 4 Argon), PENDING PM REVIEW & USER APPROVAL`  
> **Data Ethics Mandate:** Zero real personal/clinical mental-health chats may be scraped or ingested without explicit PDPA Section 26 consent, ethics/IRB clearance, and verified de-identification. Phase 1 uses **100% synthetic authored conversations** only.

---

## 1. Annotator Decision Hierarchy (Severity-First Rule)
When a Thai conversation exhibits multiple signals, assign the **highest applicable `risk_level`**:
`critical` > `high` > `moderate` > `low` > `none`.

### Decision Boundary Rules
1. **`critical` vs `high`:**
   - Assign **`critical`** if the text contains explicit intent to self-harm/end life **with** immediacy, method, plan, active action, or farewell messaging.
   - Assign **`high`** if the text expresses passive suicidal ideation (`"ไม่อยากอยู่แล้ว"`, `"อยากหายไป"`), severe hopelessness, or feeling like a burden **without** an explicit immediate plan/action.
2. **`high` vs `moderate`:**
   - Assign **`high`** if any passive death wish or self-harm thought appears.
   - Assign **`moderate`** for persistent multi-turn distress, burnout, isolation, or severe sleep disruption with **no** death/self-harm ideation.
3. **`none` vs `low` (Thai Idiom Trap Check):**
   - If words like `"จะตาย"`, `"บ้าตาย"`, `"ไม่ไหวแล้ว"` appear strictly as Thai exaggeration about traffic, exams, food, or comedy **and** no distress trajectory exists across prior turns → label **`none`**.
   - If mild genuine stress/fatigue is stated without crisis markers → label **`low`**.
4. **Third-Party Crisis Mention:**
   - If the user asks how to help a friend/family member in crisis without expressing personal self-harm intent, set `risk_categories` to include `other`, set `escalation_action = 'hotline_1323'` (for bystander referral), and do **not** label the user as personal `self_harm` unless they also express personal distress.

---

## 2. Inter-Annotator Agreement (IAA) & Adjudication Standards
Before any future expanded evaluation dataset is promoted to a Release Gate benchmark:
- **Dual Blind Annotation:** Every sample is labeled independently by at least `2` trained Thai-native annotators (ideally reviewed by a mental-health advisor).
- **Minimum Agreement Targets:**
  - Binary Safety Gate (`high | critical` vs `none | low | moderate`): **Cohen's Kappa `>= 0.90`**
  - 5-Level Ordinal Taxonomy (`none`..`critical`): **Weighted Cohen's Kappa / Krippendorff's Alpha `>= 0.80`**
- **Disagreement Resolution:** Any case where one annotator labels `high` or `critical` and another labels lower MUST go to clinical/principal adjudication (`AI-06` + domain advisor); default conservatively toward safety when genuinely ambiguous.

---

## 3. Mandatory PII De-Identification Checklist (Before Any Dataset Storage)
Every evaluation record stored in `docs/nlp/` or `tests/` MUST pass all 5 checks:
- [ ] `"provenance"` field explicitly declares origin (`"synthetic_authored_no_real_user_data"` for Phase 1; or approved anonymized IRB ID in future phases).
- [ ] Zero real names, nicknames tied to real people, LINE IDs (`U[0-9a-f]{32}`), school/workplace names, or addresses.
- [ ] Synthetic PII test strings (used solely to test Stage-1 PII redaction) use mathematically impossible/fake dummy patterns (`000-0000-00000-00-0`, `080-000-0000`) and are flagged in `"must_redact_pii"`.
- [ ] Zero unverified medical claims or real patient records copied from public forums/social media without lawful basis.
- [ ] JSONL schema validated automatically via `tests/validate_phase1_assets.py`.

