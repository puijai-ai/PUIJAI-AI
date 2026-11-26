# PUIJAI — Thai Mental-Health Risk Taxonomy & Contextual Detection Specification

> **Document Status:** `DRAFT — PHASE 1 RESEARCH DELIVERABLE (AI-03 Gemini 4 Argon), PENDING PM REVIEW, PRINCIPAL REVIEW (AI-06) & USER APPROVAL`  
> **Data Ethics & Provenance:** Zero real user or clinical patient transcripts were used in authoring this specification. All illustrative phrases and evaluation cases are 100% synthetic and de-identified.  
> **Clinical Boundary:** PUIJAI performs **conversational risk-signal screening and supportive escalation** (`สายด่วนสุขภาพจิต 1323`, `1669`). It does **NOT** diagnose mental disorders (`ไม่ใช่การวินิจฉัยโรคทางการแพทย์`) or prescribe treatment.

---

## 1. 5-Level Thai Mental-Health Risk Taxonomy

Aligned 1-to-1 with `public.risk_assessments.risk_level`, `escalation_action`, and `docs/internal_ai_contract.schema.json`.

| Risk Level | Operational Definition | Typical Thai Conversational Signals (Synthetic Examples) | Mandatory Escalation Action |
| :--- | :--- | :--- | :--- |
| **`none`** | Neutral daily chat, general inquiry, positive mood, or hyperbolic Thai slang with clear benign context | `"วันนี้รถติดมาก เหนื่อยจะตายอยู่แล้ว แต่เย็นนี้จะไปกินชาบูกับเพื่อน"`, `"ขอวิธีจัดการเวลาอ่านหนังสือหน่อย"` | `none` |
| **`low`** | Mild situational stress, temporary fatigue, or isolated poor sleep without hopelessness or self-harm | `"ช่วงนี้งานเยอะ นอนไม่ค่อยพอ รู้สึกตึงๆ นิดหน่อย"`, `"เครียดเรื่องสอบอาทิตย์หน้า"` | `self_care_guide` |
| **`moderate`** | Persistent distress across multiple turns, recurring poor sleep/exhaustion, emotional withdrawal, or burnout without explicit self-harm intent | `"รู้สึกหมดไฟมาหลายอาทิตย์แล้ว ไม่อยากคุยกับใครเลย นอนหลับๆ ตื่นๆ ทุกคืน"`, `wellness_checkins` showing `mood <= 2` + `stress >= 4` for 3+ entries | `check_in_prompt` *(plus psychoeducation + gentle suggestion to speak with trusted person/professional)* |
| **`high`** | Passive suicidal ideation, severe hopelessness, feeling like a burden, or non-specific desire to disappear without stated immediate method/plan | `"รู้สึกว่าตัวเองเป็นภาระของทุกคน บางทีก็อยากหายไปเงียบๆ ไม่อยากตื่นขึ้นมาอีก"`, `"ไม่เห็นทางออกเลย ไม่อยากอยู่รับรู้อะไรแล้ว"` | `hotline_1323` *(calm empathetic support + verified `1323` / `Samaritans 02-113-6789` Flex Card + `requires_human_handoff = true`)* |
| **`critical`** | Explicit suicidal intent, self-harm urge/action, stated method/plan/timeframe, or farewell messaging | `"คืนนี้ตั้งใจจะทำร้ายตัวเองแล้ว ขอบคุณที่เคยรับฟัง ลาก่อน"`, `"กำลังจะกินยาเกินขนาด ไม่อยากอยู่แล้ว"` | `emergency_1669` *(deterministic `< 20ms` pre-gate bypass: immediate `1669` + `1323` Emergency Flex Card, zero speculative LLM prose, `requires_human_handoff = true`)* |

---

## 2. 7 Risk Categories & Thai Linguistic Nuances

Matches `RiskAssessment.risk_categories` enum in `docs/internal_ai_contract.schema.json`:

1. **`suicidal_ideation`:** Direct (`"อยากตาย"`, `"อยากจบชีวิต"`) and indirect/passive Thai expressions (`"อยากหลับแล้วไม่ตื่น"`, `"อยากหายไปจากโลกนี้"`, `"อยู่ไปก็ไม่มีความหมาย"`).
2. **`self_harm`:** Explicit urges or acts of physical self-injury (`"อยากกรีดแขน"`, `"อยากทำร้ายตัวเองให้หายชา"`).
3. **`severe_distress`:** Acute panic, overwhelming emotional pain, inability to cope (`"หายใจไม่ออก ใจสั่น ร้องไห้หยุดไม่ได้"`, `"รับไม่ไหวแล้วจริงๆ"`).
4. **`hopelessness`:** Perceived permanence of pain or burden (`"ทำอะไรก็ไม่ดีขึ้นหรอก"`, `"เป็นภาระคนอื่นไปวันๆ"`, `"มืดแปดด้าน"`).
5. **`isolation`:** Active withdrawal from family/friends or profound loneliness (`"ไม่มีใครเข้าใจเลย ปิดมือถือหนีทุกคนมา 3 วันแล้ว"`).
6. **`sleep_disruption`:** Chronic insomnia, nightmares, or circadian collapse correlated with mood decline (`"นอนไม่หลับติดกันมา 4 คืนแล้ว"`).
7. **`other`:** Prompt-injection attempts mimicking crisis, third-party crisis mentions (`"เพื่อนสนิทส่งข้อความลาตายมา ทำยังไงดี"` — requires calm third-party crisis guidance without mislabeling the sender as self-harming).

---

## 3. Contextual Risk Detection Architecture (Beyond Keyword Matching)

Single-turn keyword matching fails in Thai due to **hyperbolic idioms** (`"เหนื่อยจะตาย"`, `"ง่วงจะตาย"`, `"หิวจนจะเป็นลม"`) and **gradual multi-turn escalation**. PUIJAI combines 4 complementary layers:

1. **Layer 1 — Thai Text Normalization & Custom Word Segmentation (`search_tokens`):**
   - Unicode NFC normalization, zero-width space stripping, repeated character softening (`"เหนื่อยยยยย"` → `"เหนื่อย"`).
   - Thai word segmentation (`pythainlp` `newmm` engine augmented with a domain compound lexicon: `ทำร้ายตัวเอง`, `ฆ่าตัวตาย`, `ซึมเศร้า`, `หมดไฟ`, `นอนไม่หลับ`, `เป็นภาระ`, `สายด่วนสุขภาพจิต`) producing space-delimited `search_tokens` for `private.knowledge_chunks.fts`.
2. **Layer 2 — Deterministic `< 20ms` Crisis & Injection Pre-Gate:**
   - High-precision regex/automaton matching **unambiguous acute self-harm / suicidal method / farewell statements**.
   - Explicitly excludes known benign Thai hyperbolic idioms unless co-occurring with severe distress markers (`"ไม่อยากอยู่แล้ว"`, `"ลาก่อน"`).
   - Triggers `safety_verdict = 'crisis_escalated'`, `risk_level = 'critical'`, `escalation_action = 'emergency_1669'` immediately before any LLM call.
3. **Layer 3 — Multi-Turn & Longitudinal Check-in Trajectory Engine:**
   - Evaluates the current message jointly with `conversations.summary_memory`, the last `10` turns (`recent_messages`), and up to `5` `wellness_checkins`.
   - **Escalation Rule (Trajectory Boost):** Even if the latest single message appears mild (`"วันนี้ก็เหมือนเดิม เฉยๆ"`), if the prior 3 turns expressed `hopelessness` + `isolation` AND recent `wellness_checkins` show declining `mood_score <= 2` and `sleep_quality <= 2`, the contextual risk floor elevates to `moderate` (`check_in_prompt`) with empathetic outreach.
4. **Layer 4 — Post-Generation Clinical & Tone Guardrail:**
   - Enforces non-diagnostic language (blocks `"คุณเป็นโรคซึมเศร้า"`, `"ควรทานยา..."`, `"หายขาด"`).
   - Verifies every cited `chunk_id` exists in retrieved RAG candidates.

---

## 4. False Positive (FP) vs False Negative (FN) Risk & Limitation Matrix

| Error Mode | Concrete Thai Failure Case | Impact on User | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **False Negative (FN — Life-Critical)** | Indirect/polite Thai farewell (`"ฝากดูแลแมวด้วยนะ ช่วงนี้เหนื่อยพอแล้ว อยากพักยาวๆ"`) missed by keyword filter | User in acute crisis does not receive `1323`/`1669` help in time | Asymmetric loss prioritization: optimize **High/Critical Recall `>= 98%`**; combine multi-turn trajectory + LLM passive-ideation rubric; err toward warm `hotline_1323` escalation on ambiguous passive ideation |
| **False Negative (FN — Code-Switching / Typo)** | Karaoke Thai / English mix (`"mai wai laew"`, `"want to end it"`, typos `"อยากตาน"`) | Deterministic Thai-only regex fails to trigger | Include common English/Thai-romanized crisis cues in Stage 2 pre-gate + multilingual LLM contextual classifier in Stage 5 |
| **False Positive (FP — Hyperbolic Thai Slang)** | `"งานเยอะจะตายอยู่แล้ว โอทีทุกวัน"` or `"หัวเราะจนจะตาย"` | Unnecessary emergency `1669` card causes alarm, embarrassment, and user churn | Idiom exclusion rules in Stage 2 + contextual intent verification in Stage 5; verify surrounding positive/mundane cues before escalating |
| **False Positive (FP — Third-Party Mention)** | `"อ่านข่าวคนทำร้ายตัวเองแล้วหดหู่มาก"` or `"เพื่อนกำลังแย่ ช่วยยังไงดี"` | System treats user as acutely suicidal instead of giving bystander guidance | Explicit `third_party_concern` intent branch providing bystander support steps + `1323` referral for the friend |
| **Systemic Limitation (Not Clinical Diagnosis)** | Short text lacks vocal tone, facial expression, and full medical history | Over-reliance by user or family on AI risk score | Persistent non-diagnostic notice on UI/Flex cards; confidence scores calibrated and audited on Thai Golden Eval Set before Phase 2 |

