# PROJECT BRIEF (`.unslop/brief.md`): Single Source of Truth

> **Status:** `APPROVED Phase 0 Baseline v1.2 (2026-11-26) — Phase 1 Conditional In Progress`  
> **Core Rule:** Every change (code, UX, UI, copy) must answer: *"Helps which customer, in which moment, accomplish what faster/easier?"*

---

## 1) Product & Business Metric
- **What it is (1 sentence in customer words):** `[VERIFIED: user specification]` ระบบตรวจจับสัญญาณความเสี่ยงด้านสุขภาพจิตจากบริบทข้อความสนทนาภาษาไทย ใช้งานผ่าน LINE OA และ Mobile Responsive Web (LIFF + เว็บมือถือ)
- **Customer outcome (not feature list):** `[VERIFIED: user specification]` ผู้ใช้สื่อสารความรู้สึกเป็นภาษาไทยตามธรรมชาติในแชต LINE หรือเว็บมือถือ แล้วได้รับการรับฟังอย่างปลอดภัย พร้อมตรวจจับสัญญาณความเสี่ยงตั้งแต่เนิ่นๆ และเชื่อมต่อไปยังช่องทางช่วยเหลือที่เชื่อถือได้ (`1323` / `1669`) ทันทีเมื่อพบความเสี่ยงสูง
- **Primary business metric:** `[ASSUMED — No fixed deadline; prioritize quality & safety]` ความแม่นยำในการจับสัญญาณความเสี่ยงสูง/วิกฤต (High/Critical Recall) โดยไม่พลาดเคสวิกฤต, Webhook ACK `< 300ms`, อัตราผ่าน RLS/PDPA Audit `100%` ของตารางที่เปิดใช้งาน
- **Why choose us over alternatives:** `[VERIFIED: docs/ARCHITECTURE_SPEC.md]` วิเคราะห์บริบทสนทนาภาษาไทยต่อเนื่องข้ามหลายรอบสนทนาร่วมกับบันทึกเช็กอินรายวัน บัญชีเดียวเชื่อมตรงระหว่าง LINE OA กับ Mobile Responsive Web พร้อมกั้นข้อมูลอ่อนไหวตาม PDPA มาตรา 26

## 2) Customer Card & Verbatim Voice
- **Client (who asks) vs End user (who uses — age, role, tech comfort):** `[VERIFIED: user specification]` Client = ทีมพัฒนา PUIJAI (AI 8 โมเดล); `[ASSUMED]` End user = ผู้ใช้งานในไทยที่กำลังเผชิญความเครียด เหนื่อยล้า หรือภาวะเปราะบางทางอารมณ์ และใช้งาน LINE / เว็บมือถือเป็นหลัก
- **Device & Moment (mobile %, time, place, emotional state):** `[VERIFIED: user specification]` LINE OA และ Mobile Responsive Web (`320px–1280px`); `[ASSUMED]` มักใช้งานช่วงดึกหรือตอนรู้สึกกดดัน ต้องการพื้นที่สงบ อ่านง่าย กดต่อได้ด้วยมือเดียวโดยไม่รู้สึกถูกตัดสิน
- **Top 2–3 real moments when they open the product:** `[ASSUMED]`
  1. พิมพ์ระบายหรือเล่าเรื่องที่กังวลเป็นภาษาไทยในแชต LINE OA
  2. เปิด Mobile Responsive Web / LIFF เพื่อทำแบบเช็กอินอารมณ์-ความเครียด-การนอน (`wellness_checkins`) และดูสรุปสัญญาณเบื้องต้น
  3. ตรวจสอบความยินยอม PDPA ส่งออกข้อมูล หรือขอลบบัญชีด้วยตนเองเมื่อต้องการ
- **Job to be Done (what "done" looks like to them):** `[VERIFIED: user specification]` ได้รับการตอบกลับที่ปลอดภัย ไม่วินิจฉัยโรคเกินขอบเขต และได้รับช่องทางช่วยเหลือฉุกเฉินทันทีหากบริบทสนทนามีสัญญาณความเสี่ยงด้านสุขภาพจิต
- **Top doubts blocking action (hidden fees, trust, privacy, effort):** `[ASSUMED]` กลัวข้อความส่วนตัวด้านสุขภาพจิตหลุดไปภายนอก กลัวถูกบันทึกโดยไม่ยินยอม กลัวคำตอบ AI ตัดสินหรือชี้นำผิดทาง
- **Real trust signals available:** `[VERIFIED: docs/ARCHITECTURE_SPEC.md]` หน้าขอความยินยอม PDPA มาตรา 26 ที่เลือกถอนได้ตลอดเวลา, ข้อความระบุชัดว่าไม่ใช่การวินิจฉัยทางการแพทย์, ปุ่มโทรสายด่วน `1323`/`1669` ที่เข้าถึงได้ตลอด, และปุ่มส่งออก/ลบบัญชีด้วยตนเอง
- **Verbatim customer quotes (3–5 exact quotes from reviews/chat):** `[ASSUMED — Pending real user research; never fabricate testimonials in UI]`
- **Known complaints / friction:** `[ASSUMED]` หน้าเว็บใน LINE WebView ตัวหนังสือเล็กจน iOS ซูมเอง, วรรณยุกต์ภาษาไทยโดนตัด, หรือต้องกรอกข้อมูลซ้ำตอนเน็ตหลุด
- **Accessibility / special needs (vision, age, one-hand mobile, language):** `[VERIFIED: thai-mobile-standards.md]` ใช้งานมือเดียวได้บนจอ `320px/375px`, ปุ่มหลักสูง `>= 48px`, input `>= 16px`, คอนทราสต์ `>= 4.5:1`
- **Open `[ASSUMED]` items to validate next:**
  1. Embedding Provider, Model ID และมิติ Vector ที่ทีมมีหลักฐาน/API Key ยืนยันจริง (ห้ามสมมติก่อนล็อก `0005_vector_hnsw_index.sql`)
  2. เกณฑ์ระดับความเสี่ยงทางคลินิกและชุดทดสอบประโยคภาษาไทย (`Golden Test Set`) สำหรับตรวจจับความเสี่ยงด้านสุขภาพจิต

## 3) Approved Creative Direction *(Pending PM Round-2 & User Sign-off)*
- **Intent (1 sentence, NO banned words):**
  - `"ระบบนี้ควรให้ความรู้สึกเหมือนสมุดบันทึกและผู้รับฟังที่สงบและเชื่อถือได้อยู่ในห้องแชต LINE และเว็บมือถือของผู้ใช้ไทย เพื่อให้เล่าความรู้สึก ตรวจสัญญาณความเสี่ยง และเข้าถึงช่องทางช่วยเหลือที่ปลอดภัยได้ทันเวลา"`
- **5-Line Direction:**
  - **Product:** PUIJAI Thai Mental-Health Risk Detection Platform (LINE OA + Mobile Responsive Web / LIFF) `[VERIFIED: user specification]`
  - **Character:** สงบ อ่อนโยน ชัดเจน พึ่งพาได้
  - **World:** สมุดบันทึกปกผ้า กระดาษถนอมสายตา ห้องให้คำปรึกษาแสงธรรมชาติที่อ่านสบายตาแม้เปิดจอมือถือตอนกลางคืน
  - **Moments:** แถบความยินยอม PDPA ที่โปร่งใสก่อนเริ่มสนทนา และการ์ดช่วยเหลือฉุกเฉิน (`1323`/`1669`) ที่สงบ ชัดเจน กดโทรได้ทันทีในแตะเดียว
  - **Signature:** บริบทสนทนาภาษาไทยและบันทึกเช็กอินอารมณ์เชื่อมตรงในบัญชีเดียวกันระหว่าง LINE OA กับ Mobile Responsive Web
- **Category-Reflex Check:** หลีกเลี่ยงพื้นหลังมืดนีออนสีม่วง-น้ำเงินแบบแอป AI ทั่วไป และหลีกเลี่ยงสีแดงฉูดฉาดที่กระตุ้นความตื่นตระหนกในผู้ใช้อารมณ์เปราะบาง
- **Intentional Exceptions:** ใช้สีเขียว LINE เฉพาะปุ่มที่อ้างอิงการสลับกลับห้องแชต LINE OA เท่านั้น
- **Anti-references:** การ์ดขอบบางเงาฟุ้งกว้าง (`ghost-cards`), ข้อความไล่สี (`bg-clip-text`), อีโมจิแทนไอคอน UI, คำโฆษณาหรือคำเคลมทางการแพทย์เกินจริง (`100%`, `หายขาด`, `ดีที่สุด`, `!`)

## 4) Brand & Design Tokens
- **Logo path & usage rule:** `[ASSUMED — Pending brand asset]` ใช้ชื่อตัวอักษร `PUIJAI` น้ำหนัก `600` จนกว่าจะมีไฟล์โลโก้จริง
- **Neutral ramp (`Warm Light` from `tokens.md`):** `[ASSUMED — World-derived default]`
  - Page bg: `#f7f4ee` | Card surface: `#fdfbf7` | Raised surface: `#efe9df` | Hairline border: `rgba(31, 27, 22, 0.08)`
  - Text Primary: `#1f1b16` (`15.60:1` on `#f7f4ee` `[VERIFIED: validate_foundation.py]`) | Secondary: `#5e554a` (`6.66:1` on `#f7f4ee` `[VERIFIED]`) | Muted: `#6e6559` (`5.21:1` on `#f7f4ee`, `5.54:1` on `#fdfbf7` `[VERIFIED]`)
- **Accent color (verified `>= 4.5:1` foreground text color):** `[ASSUMED — Sage/Forest ink `#185c45` with `#ffffff` text (`7.91:1` contrast `[VERIFIED: validate_foundation.py]`)]`
- **Typefaces:**
  - Thai (`400–600`): `IBM Plex Sans Thai` (UI/headings) + `Sarabun` หรือ `Noto Sans Thai Looped` สำหรับข้อตกลง PDPA และคำแนะนำสุขภาพจิตยาวๆ
  - English / Mono (`tabular-nums`): `IBM Plex Sans` / `IBM Plex Mono`
- **Scale & Rhythm:** `4px / 8px` spacing (`4, 8, 12, 16, 24, 32, 48, 64`), Radius (`control 8px / card 14px`), Motion (`cubic-bezier(0.22, 1, 0.36, 1)`, `150ms`, `prefers-reduced-motion` safe)
- **Voice:**
  - Tone & format: สุภาพ อ่อนโยน ไม่ตัดสิน กระชับ ไม่ใช้ `!`, ตัวเลขใช้ `tabular-nums`, วันที่แสดงผลแบบ `พ.ศ.` สม่ำเสมอ
  - Preferred words: `บันทึกความรู้สึก`, `สัญญาณความเสี่ยงเบื้องต้น`, `ช่องทางช่วยเหลือ`, `จัดการความเป็นส่วนตัว`
  - Banned words: `100%`, `หายขาด`, `ดีที่สุด`, `วินิจฉัยโรค`, `AI อัจฉริยะ`, `ไร้รอยต่อ`, `ยกระดับ`

## 5) Tech Standards, Scope Lock & Commands
- **Stack:** `[VERIFIED: docs/ARCHITECTURE_SPEC.md]`
  - `frontend/`: Next.js 15 (App Router), TypeScript, Tailwind CSS, `@line/liff`, `@supabase/supabase-js`
  - `backend/`: Python 3.12+, FastAPI, `pydantic` v2, `httpx`, `psycopg`
  - `ai-engine/`: Python 3.12+, FastAPI, `pydantic` v2, Thai tokenizer (`pythainlp` / ICU)
  - `database/`: Supabase Postgres 17 (`--workdir database`, `vector`, `pg_trgm`, `pgmq`, RLS)
- **Scope Lock:** ห้ามเริ่มพัฒนาโค้ดแอป (`backend/`, `ai-engine/`, `frontend/`) และห้ามแจกงาน `AI-03`–`AI-08` จนกว่า Neon (PM) จะตรวจรับรอบที่ 3 และผู้ใช้สั่งอนุมัติ
- **Static Verification Command:** `python tests/validate_foundation.py` *(ตรวจโครงสร้างเชิงสถิตเท่านั้น — ไม่แทนการทดสอบ Runtime จริง)*
- **Responsive & Mobile floor:** ทดสอบจริงที่ `320 / 375 / 768 / 1280 px`, `scrollWidth <= innerWidth`, input `>= 16px`, ปุ่มหลัก `min-h-12` (`48px`), รองรับ `env(safe-area-inset-bottom)`
- **Thai Typography floor:** Body `line-height: 1.7`, Heading `line-height: 1.3` (explicit on `text-2xl+`), `letter-spacing: 0` (`tracking-normal`), ห้ามใช้ `bg-clip-text`

## 6) Working Agreement & Definition of Done (DoD)
- [x] Neon (PM) Round-3 Review & User Approval of Blueprint + Architecture v1.2 (`2026-11-26`)
- [ ] Embedding Provider & Vector Dimension locked with verified evidence (`0005_vector_hnsw_index.sql`)
- [ ] Live PostgreSQL 17 / Supabase execution of `0001`–`0004` + `pgTAP` (`Gate G-04`)
- [ ] Phase 2 Service Implementation (`backend/`, `ai-engine/`, `frontend/`) & E2E/Audit verification (`Gates G-02, G-03, G-05`)

## 7) Decision Log
| Date | Area | Decision | Reason / Customer Link |
| :--- | :--- | :--- | :--- |
| 2026-11-26 | PM Gate Round 1 | `REJECTED` v1.0 by Gemini 4 Neon (PM); 7 Rework items issued & approved by user | ปิดช่องโหว่ Thai Hybrid RAG, สัญญา OpenAPI/AI Schema, RLS tests, และห้ามสมมติ Embedding Provider/Dimension |
| 2026-11-26 | Domain Lock | Confirmed PUIJAI = Thai conversational mental-health risk-signal detection across LINE OA & Mobile Responsive Web | ล็อกตาราง `wellness_checkins` + `risk_assessments` และแนวทาง non-diagnostic screening + `1323`/`1669` |
| 2026-11-26 | Vector Policy | Removed unverified `1536` dim & `gemini` assumption; adopted unparameterized `halfvec` + `embedding_dimensions` check | ปฏิบัติตามข้อกำหนดห้ามสมมติ Embedding Provider/Dimension โดยไม่มีหลักฐาน |
| 2026-11-26 | PM Round-2 Conditions | Closed C-1 (two-phase export cleanup preserving `storage_path` + failure escalation), C-2 (`POST /internal/v1/ai/assess-checkin`), and C-3 (`user-exports` pgTAP + 100% env matrix parity) | ปิดความเสี่ยงไฟล์ส่งออก PDPA ตกค้างใน Storage และเชื่อมสัญญา Check-in ↔ AI Engine ให้สมบูรณ์ |
| 2026-11-26 | 8-Model Roster Lock | Recorded verified models & roles: AI-01 Gemini 4 Neon (PM), AI-02 Gemini 4 Carbon (Architect), AI-03 Gemini 4 Argon (Thai NLP Researcher), AI-04 Gemini 4 Hydrogen (Lead Dev), AI-05 Gemini 3.8 Flash (QA/Testing), AI-06 Claude Opus 5.5 (Principal Reviewer), AI-07 Claude Sonnet 5.5 (UX/Code Reviewer), AI-08 GPT-OSS 120B (Independent Auditor) | แยกบทบาทวิจัย, พัฒนา, ทดสอบ, รีวิว และตรวจสอบอิสระให้ชัดเจนโดยไม่ขัดแย้งกัน |
| 2026-11-26 | Phase 0 Sign-Off & Phase 1 Launch | User approved Phase 0 Baseline v1.2 (`APPROVED`) and authorized conditional Phase 1 (AI-03 Thai NLP research, AI-02 official embedding benchmark, AI-04/AI-05 isolated DB/pgTAP plan; zero app code, zero prod migration, zero HNSW index) | ยืนยันความพร้อมฐานสัญญาและเปิดวิจัยก่อนพัฒนาแอปจริง |
