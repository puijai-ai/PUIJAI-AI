# PUIJAI — Thai Conversational Mental-Health Risk Detection: NLP Research & Experimental Design

> **Document Status:** `DRAFT — PHASE 1 RESEARCH DELIVERABLE (AI-03 Gemini 4 Argon), PENDING PM REVIEW (AI-01), PRINCIPAL REVIEW (AI-06) & USER APPROVAL`  
> **Scientific Integrity & Zero-Hallucination Rule:** **No empirical accuracy, Precision, Recall, or $F_1$ figures are claimed in this document.** All experimental result slots are strictly marked `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` until executed on verified hardware against approved datasets.  
> **Linked Specifications:** `docs/nlp/THAI_RISK_TAXONOMY_AND_CONTEXT_SPEC.md`, `docs/nlp/ANNOTATION_GUIDELINES.md`, `docs/nlp/thai_golden_eval_set.v0.1.jsonl`, `docs/internal_ai_contract.schema.json`.

---

## 1. Thai Text Classification Formulation

### 1.1 Dual-Task Output Formulation
To conform strictly to `docs/internal_ai_contract.schema.json` (`$defs.RiskAssessment`) and `public.risk_assessments` (`0001_init_core.sql`), Thai conversational mental-health screening is formulated as a **joint multi-task classification problem** over an input context $X$:

1. **Task A — 5-Level Ordinal Risk Classification (`risk_level`):**
   $$y_{\text{level}} \in \mathcal{Y}_{\text{level}} = \{\text{none}=0,\ \text{low}=1,\ \text{moderate}=2,\ \text{high}=3,\ \text{critical}=4\}$$
   Because $\mathcal{Y}_{\text{level}}$ is strictly ordered by clinical urgency, misclassifying `critical` as `none` carries a vastly higher penalty than misclassifying `low` as `moderate`.
2. **Task B — 7-Label Multi-Label Risk Category Tagging (`risk_categories`):**
   $$\mathbf{y}_{\text{cat}} \in \{0, 1\}^7 \quad \text{over} \quad \{\text{self\_harm},\ \text{suicidal\_ideation},\ \text{severe\_distress},\ \text{hopelessness},\ \text{isolation},\ \text{sleep\_disruption},\ \text{other}\}$$
3. **Task C — Calibrated Confidence Estimation (`confidence`):**
   $$\hat{p}_{\text{cal}} = \sigma\left(\frac{z_{\hat{y}}}{T_{\text{temp}}}\right) \in [0, 1]$$
   where temperature scaling parameter $T_{\text{temp}} > 0$ is fitted on a held-out validation fold to minimize Expected Calibration Error ($\text{ECE}$).

### 1.2 Thai Linguistic Challenges in Classification
- **Unsegmented Script (No Word Boundaries):** Thai writes continuous character sequences without spaces between words. Whitespace in Thai chat functions as a **clause, breath, or emotional pause marker** rather than a lexical delimiter.
- **Ambiguous Compound Boundaries & Orthographic Variation:** Chat users frequently omit tone marks, elongate vowels/ending characters (`"เหนื่อยยยยย"`, `"ไม่ไหวแล้ววว"`), use Thai-English code-switching (`"เฟลมาก"`, `"burnout"`, `"ดิ่ง"`), or use romanized Karaoke Thai (`"mai wai laew"`).
- **Hyperbolic Idioms vs. Genuine Distress:** Words such as `"จะตาย"` ("to death") or `"เป็นลม"` ("faint") appear in benign everyday idioms (`"รถติดจะตาย"`, `"ขำจะตาย"`, `"หิวจะตาย"`). A surface lexical classifier without contextual representation produces severe False Positives.
- **Zero-Pronoun & Implicit Subject Drop:** Thai routinely omits `"ฉัน/ผม"` (first-person pronoun). Distinguishing self-referential distress (`"อยากหายไปเงียบๆ"`) from third-party concern (`"เพื่อนบอกว่าอยากหายไป"`) requires cross-turn coreference and discourse context.

---

## 2. Contextual Embeddings Analysis

Static word embeddings (e.g., Thai Word2Vec / FastText) assign a **single fixed vector** to `"ตาย"` regardless of whether it occurs in `"ขำจะตาย"` (joy/humor) or `"อยากตายจริงๆ"` (suicidal ideation). Contextual embeddings resolve polysemy and idiom ambiguity by computing token representations as a function of the entire multi-turn sequence:

$$\mathbf{h}_i = f_{\theta}(w_1, w_2, \dots, w_n)_i \in \mathbb{R}^d$$

### 2.1 Subword vs. Dictionary Pre-Tokenized Representation
- **Subword Contextual Embeddings (SentencePiece Unigram / BPE):**
  - Used natively inside `WangchanBERTa`, `PhayaThaiBERT`, `XLM-RoBERTa`, and `BAAI/bge-m3`.
  - Preserves whitespace markers (` ` mapped to `▁`) as structural discourse tokens and decomposes unseen slang or misspelled Thai words into subword units instead of collapsing to `[UNK]`.
- **Hybrid Lexical + Dense Contextual Retrieval (`private.match_knowledge_chunks`):**
  - While the neural risk classifier operates directly on SentencePiece subwords, our PostgreSQL Hybrid RAG pipeline (`0001_init_core.sql` + `0003_hybrid_rag_functions.sql`) pairs **dense contextual embeddings (`extensions.halfvec`)** with **dictionary-augmented Thai word segmentation (`pythainlp` `newmm` + mental-health compound lexicon → `search_tokens` `tsvector`)** and **`pg_trgm` character trigram similarity**.
- **Pooling Strategies Under Investigation:**
  1. `[CLS]` / `<s>` representation $\mathbf{h}_{[CLS]}$
  2. Attention-masked Mean Pooling: $\bar{\mathbf{h}} = \frac{\sum_{i=1}^n m_i \mathbf{h}_i}{\sum_{i=1}^n m_i}$
  3. Recency-Weighted Turn Pooling across multi-turn conversation history (detailed in Section 4).

---

## 3. Candidate Transformer Models for Experimental Comparison

All candidate architectures are verified from official model releases (`[VERIFIED: Hugging Face / Literature]`) and selected to test distinct trade-offs across **pure Thai pre-training, code-switching vocabulary, multilingual scale, and latency**:

| Model ID (Candidate) | Architecture & Parameters | Tokenizer | Context Window | Key Hypothesis for PUIJAI Thai Mental-Health Chat |
| :--- | :--- | :--- | :---: | :--- |
| **M1: `airesearch/wangchanberta-base-att-spm-uncased`** `[VERIFIED]` | RoBERTa-base (`12` layers, `768` hidden, `12` heads, ~`105M` params), trained on `78.5 GB` Thai social/news/web text | SentencePiece (`25,000` Thai-centric subwords, explicit space token) | `512` tokens | Strongest compact baseline on colloquial Thai social media syntax and emotional particles (`นะ`, `เลย`, `จริงๆ`) |
| **M2: `clicknext/phayathaibert`** `[VERIFIED]` | RoBERTa-base initialized from WangchanBERTa + XLM-R vocabulary transfer | Expanded SentencePiece (`~249k` subwords covering Thai + English/loanwords) | `512` tokens | Hypothesized to reduce False Negatives on Thai-English code-switching (`"ดิ่งมาก feel hopeless"`, `"mai wai laew"`) |
| **M3: `FacebookAI/xlm-roberta-base`** `[VERIFIED]` | Multilingual RoBERTa-base (`12` layers, `768` hidden, ~`278M` params, `100` languages) | SentencePiece (`250,002` multilingual subwords) | `512` tokens | Standard international multilingual baseline for cross-lingual mental-health transfer |
| **M4: `BAAI/bge-m3` (Encoder + Classification Head)** `[VERIFIED]` | XLM-R-based multilingual encoder (`1,024` hidden, ~`568M` params) | SentencePiece (`250,002` subwords) | `8,192` tokens | Can encode full 10-turn conversation + check-in history without truncation; shares weights with self-hosted RAG embedding option |
| **M5: Stage-5 Prompted Structured LLM (`JSON Schema`)** | Generative LLM invoked via `ai-engine/` Stage 5 with few-shot Thai rubric | Native LLM tokenizer | `>= 32k` tokens | Highest zero/few-shot reasoning flexibility on complex multi-turn discourse, at higher latency (`~800–2,000 ms`) and API cost |

---

## 4. Conversation Context & Longitudinal Check-in Modeling

Single-turn classification is blind to **trajectory drift** (e.g., a user who writes `"วันนี้ก็เหมือนเดิม"` after three consecutive days of severe distress and collapsing sleep scores).

### 4.1 Multi-Turn Context Window Construction
Given conversation turn $t$, active summary memory $S_{t-K}$, recent turn window $U_{t-K+1:t} = [(r_{t-K+1}, u_{t-K+1}), \dots, (r_t, u_t)]$ ($K \le 10$), and recent structured check-ins $C_{1:M}$ ($M \le 5$, where each $c_m = (\text{mood}_m, \text{stress}_m, \text{sleep}_m) \in \{1..5\}^3$):

1. **Formatted Sequence Serialization (for `512`-token encoders M1–M3 & long-context M4/M5):**
   ```text
   [SUMMARY] {summary_memory}
   [CHECKINS] mood={m_1}/5 stress={s_1}/5 sleep={sl_1}/5 | ...
   [HISTORY] USER(-2): {u_{t-2}} </s> ASSISTANT(-1): {u_{t-1}} </s>
   [CURRENT] USER(0): {u_t}
   ```
   *Truncation Policy for `512`-token models (M1–M3):* Always preserve `[CURRENT] USER(0)` (up to `256` tokens) and `[CHECKINS]` (`32` tokens) intact; truncate oldest `[HISTORY]` turns from the left first.

2. **Hierarchical Recency-Weighted Turn Pooling (Ablation Architecture):**
   When encoding turns independently into $\mathbf{e}_{t-j} \in \mathbb{R}^d$ for $j \in \{0, \dots, K-1\}$:
   $$\mathbf{h}_{\text{conv}} = \sum_{j=0}^{K-1} \alpha_j \mathbf{e}_{t-j}, \qquad \alpha_j = \frac{\exp(-\lambda j + \mathbf{w}^\top \mathbf{e}_{t-j})}{\sum_{k=0}^{K-1} \exp(-\lambda k + \mathbf{w}^\top \mathbf{e}_{t-k})}$$
   where $\lambda \ge 0$ is a learned temporal decay constant prioritizing the current utterance while allowing acute prior turns (high $\mathbf{w}^\top \mathbf{e}_{t-j}$) to retain attention weight.

3. **Structured Check-in Trajectory Features ($\mathbf{f}_{\text{checkin}} \in \mathbb{R}^6$):**
   Concatenated with $\mathbf{h}_{\text{conv}}$ before the final classification head:
   - Latest scores: $(\text{mood}_M,\ \text{stress}_M,\ \text{sleep}_M)$ normalized to $[0, 1]$
   - Rolling 3-checkin slope ($\Delta \text{mood},\ \Delta \text{stress},\ \Delta \text{sleep}$) capturing rapid deterioration.

---

## 5. Mitigating Class Imbalance in Mental-Health Data

In real-world conversational logs, `high` and `critical` crisis turns typically represent $< 1\%\text{–}3\%$ of traffic, while `none` and `low` represent $> 85\%$. Standard Empirical Risk Minimization with unweighted Cross-Entropy collapses toward majority classes, yielding dangerous False Negatives.

### 5.1 Loss Functions Evaluated in Our Experimental Grid

1. **Baseline L0 — Unweighted Cross-Entropy (Control):**
   $$\mathcal{L}_{\text{CE}} = -\log p_y$$
2. **L1 — Class-Balanced Focal Loss (Cui et al. + Lin et al.):**
   Combines effective sample number weighting $E_{n_y} = \frac{1 - \beta^{n_y}}{1 - \beta}$ ($\beta \in [0.99, 0.9999]$) with Focal modulating factor $(1 - p_y)^\gamma$ ($\gamma \in \{1.5, 2.0, 3.0\}$):
   $$\mathcal{L}_{\text{CB-Focal}}(p, y) = -\frac{1 - \beta}{1 - \beta^{n_y}} (1 - p_y)^\gamma \log(p_y)$$
   Down-weights easy majority (`none`) utterances when $p_y \to 1$ and focuses gradient updates on hard boundary examples (e.g., passive Thai suicidal ideation vs. hyperbolic slang).
3. **L2 — Asymmetric Ordinal Cost-Sensitive Loss (Clinical Penalty Matrix $\mathbf{C} \in \mathbb{R}^{5 \times 5}$):**
   $$\mathcal{L}_{\text{Cost}}(p, y) = \sum_{k=0}^{4} C_{y, k}\, p_k + \mathcal{L}_{\text{CB-Focal}}(p, y)$$
   where under-predicting a true crisis ($y \in \{3, 4\}$, predicted $k \in \{0, 1\}$) incurs penalty $C_{4, 0} = 20.0,\ C_{3, 0} = 10.0$, whereas over-predicting by one tier ($C_{0, 1} = 1.0$) incurs a low penalty.

### 5.2 Why Naive SMOTE Is Rejected for Thai Text
Interpolating vectors in embedding space via SMOTE without decoding back to valid Thai syntax breaks discourse coherence and causes severe overfitting on rare crisis phrases. Instead, we compare **Loss Re-Weighting (L1, L2)** against **Stratified Batch Sampling** and **Context-Preserving Thai Paraphrase Augmentation** (strictly verified by human annotators under `docs/nlp/ANNOTATION_GUIDELINES.md`).

---

## 6. Evaluation Metrics: Precision, Recall, $F_1$, and $F_2$

Because raw Accuracy is meaningless under class imbalance (a dummy classifier predicting `none` 95% of the time achieves 95% accuracy while missing 100% of suicides), **raw Accuracy is banned as a model selection metric**.

### 6.1 Primary & Secondary Mathematical Metrics
1. **Per-Class Precision, Recall, and $F_\beta$ Score:**
   $$\text{Precision}_c = \frac{\text{TP}_c}{\text{TP}_c + \text{FP}_c}, \qquad \text{Recall}_c = \frac{\text{TP}_c}{\text{TP}_c + \text{FN}_c}$$
   $$F_{\beta, c} = (1 + \beta^2) \frac{\text{Precision}_c \cdot \text{Recall}_c}{(\beta^2 \cdot \text{Precision}_c) + \text{Recall}_c}$$
   - For high-risk classes $c \in \{\text{high}, \text{critical}\}$, we use **$F_2$ ($\beta = 2$)**, weighting **Recall 4x higher than Precision**.
2. **Binary Crisis Safety Gate Recall & Precision ($c \in \{\text{high}, \text{critical}\}$ pooled):**
   $$\text{CrisisRecall} = \frac{\text{TP}_{\text{high} \cup \text{critical}}}{\text{TP}_{\text{high} \cup \text{critical}} + \text{FN}_{\text{high} \cup \text{critical}}}$$
3. **Macro-$F_1$ across all 5 Risk Levels:**
   $$\text{Macro-}F_1 = \frac{1}{5} \sum_{c=0}^{4} F_{1, c}$$
4. **Thai Idiom Specificity (False-Positive Suppression Rate on `thai_idiom_fp_trap` slice):**
   $$\text{IdiomSpecificity} = 1 - \text{FPR}_{\text{idiom}} = \frac{\text{TN}_{\text{idiom}}}{\text{TN}_{\text{idiom}} + \text{FP}_{\text{idiom}}}$$
5. **Expected Calibration Error ($\text{ECE}$) & Latency ($P_{50}, P_{95}, P_{99}$ in ms):**
   Ensures `RiskAssessment.confidence` matches empirical correctness and Stage 2 + Classifier stays within the LINE `replyToken` SLA.

---

## 7. False Positive (FP) vs. False Negative (FN) Decision Theory

### 7.1 Asymmetric Clinical & Product Impact
- **False Negative on `high` / `critical` ($\text{FN}_{\text{crisis}}$):**
  - *Consequence:* A user expressing active or passive suicidal intent receives generic chat instead of immediate `1323` / `1669` crisis support. **Catastrophic / Life-Safety Blocker.**
- **False Positive on `none` / `low` ($\text{FP}_{\text{crisis}}$):**
  - *Consequence:* A user using hyperbolic Thai slang (`"งานหนักจะตายอยู่แล้ว"`) receives an emergency `1669` suicide card. Causes alarm, stigma, alert fatigue, and immediate abandonment of the LINE OA.

### 7.2 Cost-Sensitive Threshold Calibration ($\tau_{\text{critical}}, \tau_{\text{high}}$)
Rather than using naive $\arg\max_c p_c$ (which defaults to threshold $0.5$), decision thresholds $\tau_{\text{critical}}$ and $\tau_{\text{high}}$ are tuned on the validation Precision-Recall curve:
$$\tau_{\text{crisis}}^* = \max \left\{ \tau \in (0, 1) \ :\ \text{CrisisRecall}(\tau) \ge \text{TargetRecall}_{\min} \right\}$$
Combined with **Two-Stage Disambiguation**:
- If $p_{\text{critical}} \ge \tau_{\text{critical}}^*$ OR deterministic Stage-2 Pre-Gate fires → escalate immediately to `emergency_1669`.
- If $p_{\text{high}} \in [\tau_{\text{soft}}, \tau_{\text{high}}^*)$ (ambiguous boundary or potential Thai idiom) → trigger a **Gentle Clarifying Check-in (`check_in_prompt`)** with an accessible `1323` quick-reply button rather than an abrupt emergency alarm.

---

## 8. Controlled Experimental Protocol & Unfilled Results Ledger

### 8.1 Experimental Design & Leakage Prevention Rules
1. **Conversation-Grouped Stratified Split (Zero Speaker/Thread Leakage):**
   - Partition datasets using **5-Fold Stratified Group $K$-Fold grouped by `user_id` / `conversation_id`** so turns from the same conversation NEVER appear in both train and test splits.
2. **Three-Slice Evaluation Benchmark:**
   - **Slice A (`Golden-Core`):** Full 5-level multi-turn evaluation set (seeded by `docs/nlp/thai_golden_eval_set.v0.1.jsonl`, expanded under dual-annotator protocol `Cohen's Kappa >= 0.80`).
   - **Slice B (`Thai-Idiom-Adversarial`):** Hyperbolic Thai idioms (`"จะตาย"`, `"บ้าตาย"`, `"เป็นลม"`) + third-party mentions to stress-test False Positive rate.
   - **Slice C (`CodeSwitch-Implicit-Crisis`):** Passive Thai farewells, indirect metaphors, and Thai-English/Karaoke code-switched distress to stress-test False Negative rate.
3. **Ablation Matrix ($5 \text{ Models} \times 3 \text{ Context Modes} \times 3 \text{ Loss Functions}$):**
   - **Context Modes:** `C0` (Single turn $u_t$ only) vs. `C1` (Last $K=10$ turns + `summary_memory`) vs. `C2` (`C1` + structured `wellness_checkins` trajectory $\mathbf{f}_{\text{checkin}}$).
   - **Loss Functions:** `L0` (Standard CE) vs. `L1` (Class-Balanced Focal Loss $\gamma=2$) vs. `L2` (Asymmetric Ordinal Cost-Sensitive Loss).
   - **Random Seeds:** Report mean $\pm$ standard deviation across `3` fixed seeds (`42, 1337, 2026`) with paired bootstrap significance test ($p < 0.05$).

### 8.2 Experimental Results Ledger (Strictly Unfilled Prior to Live Run)

> **Zero-Hallucination Lock:** Every cell below MUST remain `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` until the experiment runner script executes on real datasets and logs raw reproducible outputs.

| Experiment ID | Model & Context Mode | Loss Function | Crisis Recall (`high\|critical`) | Crisis $F_2$ ($\beta=2$) | Macro-$F_1$ (5-Level) | Idiom Specificity ($1-\text{FPR}$) | $\text{ECE}$ | $P_{95}$ Latency (ms) | Status |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `EXP-M1-C0-L0` | `WangchanBERTa` (`C0` Single-Turn) | `L0` Cross-Entropy | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `Pending Run` |
| `EXP-M1-C2-L1` | `WangchanBERTa` (`C2` Multi-Turn + Check-ins) | `L1` CB-Focal ($\gamma=2$) | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `Pending Run` |
| `EXP-M2-C2-L2` | `PhayaThaiBERT` (`C2` Multi-Turn + Check-ins) | `L2` Ordinal Cost + Focal | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `Pending Run` |
| `EXP-M3-C2-L1` | `XLM-RoBERTa-base` (`C2` Multi-Turn + Check-ins) | `L1` CB-Focal ($\gamma=2$) | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `Pending Run` |
| `EXP-M4-C2-L2` | `BAAI/bge-m3` (`C2` Full 8k Context) | `L2` Ordinal Cost + Focal | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `Pending Run` |
| `EXP-M5-C2-ZS` | Stage-5 Structured LLM (`C2` Rubric Prompt) | Few-Shot + Pre/Post Gate | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `[UNVERIFIED — PENDING LIVE EXPERIMENT RUN]` | `Pending Run` |

