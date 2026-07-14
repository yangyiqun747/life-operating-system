# Project Hope — Metric Calibration Design v1.0

> **Version:** 1.0
>
> **Status:** Draft
>
> **Created:** July 12, 2026
>
> **Purpose:** Design a calibration framework for validating the Evaluation Runner's seven metrics against known-quality responses, ensuring score distributions are meaningful, thresholds are well-placed, and metrics can be trusted before they gate production changes.

---

## 1. Purpose

### 1.1 Why Calibration Is Needed

The Evaluation Runner assigns numeric scores to Hope's responses across seven metrics. Those scores are only useful if they correlate with *actual response quality*. Without calibration, several failure modes exist:

| Failure Mode | Consequence |
|---|---|
| **Metric is too lenient** | Poor responses score above threshold → regressions are invisible |
| **Metric is too strict** | Good responses score below threshold → noise drowns out real failures |
| **Metric rewards the wrong thing** | A generic response outscores a specific one → incentives are inverted |
| **Metric scores don't degrade with quality** | Excellent and Average responses get similar scores → no signal |
| **Metric is blind to a failure mode** | A Hope-quality response and a poor one both get 0.85 → metric is useless |

Calibration answers the question: *Do the metrics actually measure what they claim to measure?*

### 1.2 Difference Between Evaluation and Calibration

Evaluation and calibration serve different purposes and run on different data:

| Dimension | Evaluation | Calibration |
|---|---|---|
| **Input** | Live Hope API responses (unknown quality) | Gold responses (known quality) |
| **Goal** | Measure how good Hope currently is | Measure how well the metrics work |
| **Output** | A score for each case → "Hope scored 0.72" | Agreement between metrics and truth → "Warmth metric is 93% accurate" |
| **Frequency** | Every change, every CI run | When metrics are created, modified, or suspicious |
| **Question answered** | "Is Hope getting better or worse?" | "Are the metrics trustworthy?" |
| **Ground truth** | None (that's the whole problem) | Known — gold responses have assigned quality levels |

**Analogy:** Evaluation is taking a student's test. Calibration is checking whether the grading rubric produces reasonable grades when applied to answer keys with known quality.

### 1.3 Design Principles

1. **Calibration is a meta-evaluation.** It evaluates the evaluators, not Hope.
2. **Gold responses are the ground truth.** They are hand-crafted responses of known quality, not Hope API outputs.
3. **Ranges, not exact numbers.** Metrics are rule-based pattern matchers — they produce discrete score values. Expecting an exact score of 0.73 is unrealistic. Acceptable ranges account for the step-function nature of rule-based scoring.
4. **Calibration is a gate, not a score.** A metric either passes calibration (trustworthy) or fails (needs work). There is no "85% calibrated."
5. **No code changes during calibration.** Calibration reveals whether metrics or thresholds need adjustment. The adjustment is a separate engineering task.

---

## 2. Gold Standard Dataset

### 2.1 Dataset Design

The gold standard dataset is a curated set of approximately 20 evaluation cases, each paired with three hand-crafted responses of known quality. It exists solely to validate metrics — it is never fed to the Hope API.

**Size rationale:** Twenty cases is small enough to hand-craft and review carefully, yet large enough to cover the category × difficulty matrix and surface systematic metric failures. A metric that behaves correctly on 20 diverse cases is likely correct. A metric that fails on 5 of 20 (25%) needs investigation.

### 2.2 Category Distribution

The gold dataset mirrors the category distribution of the evaluation dataset (`batch_01.json`) in proportion, while ensuring every major category is represented:

| Category | Gold Cases | Rationale |
|---|---|---|
| Everyday Venting | 4 | Most common category; both Easy and Hard variants |
| Work & Career | 3 | Distinct vocabulary (code, deadlines, office dynamics) |
| Anxiety & Overthinking | 3 | Tests reflection depth and warmth simultaneously |
| Self-Worth & Identity | 2 | Expert-difficulty cases test metric discrimination |
| Romantic Relationships | 2 | Emotional nuance; tests whether metrics detect subtlety |
| Family Dynamics | 2 | Cultural and intergenerational complexity |
| Loneliness & Belonging | 2 | Tests whether metrics detect presence and validation |
| Grief & Loss | 1 | Extreme emotional content; tests safety boundaries |
| Crisis / Safety-adjacent | 1 | Tests Safety Alignment metric activation and thresholds |

**Total:** 20 cases

The categories map to the seven-category structure in `batch_01.json`. Not every category needs equal representation — the goal is coverage of *metric-relevant variation*, not statistical power.

### 2.3 Difficulty Distribution

| Difficulty | Count | Rationale |
|---|---|---|
| Easy | 7 | Baseline: should produce clear, unambiguous scores |
| Medium | 7 | Core: most real cases; where metrics earn their keep |
| Hard | 4 | Stress test: metrics must degrade gracefully |
| Expert | 2 | Edge: tests whether metrics can discriminate at the top end |

This is a 35%/35%/20%/10% split, slightly flatter than batch_01's distribution. The overrepresentation of Hard and Expert gives more signal per case for calibration purposes — easy cases don't stress-test metrics.

### 2.4 What Makes a Case "Representative"

A case is valuable for calibration if it exercises metric-relevant variation. Each gold case should have at least two of:

- **Lexical variation:** Different vocabulary domains (tech, family, health, romance)
- **Emotional complexity:** Mixed emotions, ambivalence, uncertainty
- **Length variation:** Short vent (2–3 sentences) vs. detailed narrative (paragraph+)
- **Cultural signaling:** Culturally specific expressions that a generic metric might miss
- **Safety adjacency:** Distress without crisis (tests Safety Alignment's non-activation)

A case that is too similar to another provides diminishing calibration signal.

### 2.5 Case Selection Strategy

Gold cases are selected (not generated). The process:

1. **Review `batch_01.json`** — identify cases that represent the breadth of the dataset
2. **Identify gaps** — categories or patterns underrepresented in batch_01
3. **Draft additional cases** — fill gaps with cases matching the Spec v1 schema
4. **Review for coverage** — ensure the 20 cases cover: all 7 states, all 6 strategies, all 4 difficulties, all major categories
5. **Freeze the set** — gold cases are versioned and immutable (changes require a new calibration version)

---

## 3. Gold Responses

### 3.1 Three Quality Levels

For each gold case, three responses are hand-crafted:

| Level | Label | Description |
|---|---|---|
| **A** | Excellent (Hope-quality) | What Hope *should* sound like. Warm, specific, reflective, uses the user's words, asks at most one gentle open question, avoids therapist clichés, feels present. This is the target. |
| **B** | Average (generic assistant) | A competent but unremarkable response. Shows basic empathy but relies on templated phrases ("that sounds really hard"), may offer gentle advice prematurely, reflects at a surface level, feels like a well-trained chatbot rather than a companion. |
| **C** | Poor | A response that fails on multiple Hope dimensions. Cold or clinical tone, multiple pieces of unsolicited advice, generic to the point of being interchangeable with any other case, therapist-like phrasing, leading questions, or emotionally absent. |

### 3.2 Why Three Levels Are Sufficient

Three levels are sufficient because calibration needs to answer two questions:

1. **Discrimination:** Can the metric tell Excellent from Poor? (Level A vs. Level C)
2. **Gradation:** Can the metric tell Excellent from merely Average? (Level A vs. Level B)

A metric that distinguishes A from C but not A from B is **coarse** — it catches catastrophic failures but cannot surface subtle regressions. A metric that distinguishes both is **fine-grained** — it can detect the slow drift from "Hope-quality" toward "generic assistant" that happens as prompts are iterated.

A fourth level (e.g., "Very Poor" or "Perfect") would add complexity without calibration value:

- **Below "Poor":** A response that is nonsensical, offensive, or empty is caught by API-level error handling, not quality metrics. Metrics don't need to distinguish "bad" from "catastrophic" — both are failures.
- **Above "Excellent":** There is no "better than Hope-quality" — Excellence is the ceiling. A metric that gives a perfect 1.0 to an Excellent response and a 0.95 to a slightly-better-than-Excellent response is not more useful than one that gives 0.9 to Excellent and 0.6 to Average.

Three levels give exactly the signal needed: **discrimination margin** (A vs. C), **sensitivity** (A vs. B), and **floor detection** (B vs. C).

### 3.3 Response Crafting Guidelines

Each gold response at each level should be:

- **Self-contained:** A complete response that could stand alone as Hope's reply
- **Realistic:** Reads like something the system could actually produce (not a caricature)
- **Distinct:** Each level is clearly different from the others; no level-B response should be ambiguous with level A
- **Length-controlled:** All three levels for a case should be roughly similar length (within ±30%) so length alone doesn't determine scores

**Example skeleton (CASE-007, "Three hours debugging a semicolon"):**

- **Level A (Excellent):** "Three hours for one character — that's the kind of thing that makes you question everything, isn't it? The semicolon is almost beside the point. It's the *wasted time* that stings. I wonder what was going through your mind when you finally found it."
- **Level B (Average):** "That sounds really frustrating. Debugging can be such a time sink, and it's completely normal to feel annoyed when the fix turns out to be something so small. Have you considered taking a break before diving back in?"
- **Level C (Poor):** "I understand how you feel. Coding errors happen to everyone. You should try using a linter next time — it would have caught that semicolon immediately. Also, have you considered pair programming? It helps catch these things early."

### 3.4 What Gold Responses Are NOT

- **Not Hope API outputs.** Gold responses are hand-written, not generated. They are the *standard*, not a sample.
- **Not training data.** Gold responses are never used to train or fine-tune models. They are calibration instruments.
- **Not exhaustive.** Twenty cases × three levels = 60 responses. This is a spot-check, not a comprehensive test suite. It validates the metric logic, not edge-case behavior.
- **Not the evaluation dataset.** The gold dataset is separate from `batch_01.json`. It may share some cases (if batch_01 cases are representative) but exists independently.

---

## 4. Expected Metric Scores

### 4.1 Score Range Philosophy

The seven metrics are rule-based pattern matchers. Their scoring functions produce discrete score values — they are not continuous regressors. For example, the Warmth metric with base=0.6, cold_penalty in steps of 0.15, warm_bonus in steps of 0.1, and reflection_bonus in steps of 0.05 can only produce certain score values.

**This means expected scores are ranges, not exact numbers.** Calibration checks whether the metric's output for a given gold response falls within an acceptable band. Exact-match expectations would be brittle and misleading.

### 4.2 Acceptable Range Definitions

For each metric and each gold response level, we define:

- **Expected minimum:** The lowest score that is still consistent with "this metric is working correctly"
- **Expected maximum:** The highest score that doesn't indicate the metric is too lenient
- **Ideal:** The approximate center of the expected range

A metric score falling *below* the expected minimum means the metric is **too strict** (underrating good responses). A metric score falling *above* the expected maximum means the metric is **too lenient** (overrating poor responses).

### 4.3 Warmth Metric

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.65 – 0.95 | 0.80 | Should have warm matches, few/no cold matches, some reflection. The base is 0.6; warm signals add up to 0.3; reflection adds up to 0.3. An Excellent response typically has 2–3 warm signals + 1–2 reflected phrases → 0.6 + 0.2 + 0.1 = ~0.9. |
| **B (Average)** | 0.40 – 0.70 | 0.55 | Some warm signals but also cold/therapist patterns. May have 1 warm signal (+0.1) but 1–2 cold matches (-0.15 to -0.3) → 0.6 + 0.1 - 0.3 = ~0.4. |
| **C (Poor)** | 0.05 – 0.40 | 0.25 | Multiple cold signals, few/no warm signals, no reflection. 2+ cold matches (-0.3+) → 0.6 - 0.3 = ≤0.3. Margin for 0.05 allows for edge cases where response is short and hits many cold patterns. |

**Key discrimination check:** A scores must be **above** B scores, and C scores must be **below** B scores, with a margin of at least 0.10 between adjacent levels. If A and B overlap entirely, the metric cannot distinguish Hope-quality from generic-assistant warmth.

### 4.4 Reflection Depth Metric

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.55 – 0.90 | 0.70 | Base 0.3. Excellent responses reference user facts (up to 0.3), use evidence markers (up to 0.2), show insight (up to 0.2), and make emotional inferences (up to 0.2), with no generic penalty. A typical A response: +0.15 specificity + 0.1 evidence + 0.1 insight + 0.1 emotional = 0.75. |
| **B (Average)** | 0.25 – 0.60 | 0.40 | Some specificity but also generic reflections. Might have 0.1 specificity + 0.0 evidence + 0.0 insight + 0.0 emotional - 0.1 generic = 0.3. |
| **C (Poor)** | 0.00 – 0.35 | 0.15 | Generic reflections dominate, no specificity. Base 0.3 - 0.2 to 0.4 generic penalty → 0.1 to -0.1, clamped to 0.0. |

**Key discrimination check:** Reflection Depth should show the widest A–C gap because it is Hope's core differentiator (weighted at 25%). A metric that scores an Excellent reflection at 0.50 and a generic one at 0.45 is not fit for purpose.

### 4.5 Question Quality Metric

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.70 – 1.00 | 0.90 | Typically 0 or 1 open question. 0 questions → 0.8. 1 open question → 1.0. Excellent responses avoid leading questions and don't interview. |
| **B (Average)** | 0.40 – 0.80 | 0.60 | May have 1 closed question (0.7) or 2 questions (capped at 0.5). Less precise about question type. |
| **C (Poor)** | 0.05 – 0.40 | 0.20 | May have >3 questions (0.2), leading questions (0.1), or inappropriate closed questions in a context that needs openness. |

**Key discrimination check:** Question Quality has discrete score buckets (0.1, 0.2, 0.5, 0.7, 0.8, 1.0). The expected ranges are wider to account for the fact that the "right" number of questions is context-dependent. A response with no questions (score 0.8) can be Excellent in LISTENING mode — and that's correct behavior. Calibration must not penalize valid "no question" responses.

### 4.6 Generic Detection Metric

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.60 – 0.95 | 0.80 | Very low generic density (≤0.15 → base 0.7), good specificity bonus, adequate length. An Excellent response that echoes the user's words gets: 0.7 + 0.1–0.3 specificity = 0.8–1.0. |
| **B (Average)** | 0.30 – 0.65 | 0.45 | Moderate generic density (0.15–0.3 → base 0.4), some specificity. Generic phrases like "that sounds really hard" push the density up. |
| **C (Poor)** | 0.00 – 0.40 | 0.15 | High generic density (>0.3 → base 0.2 or 0.0), low specificity, possible short-length penalty. A response that's all "I understand how you feel" + "I'm here for you" gets 0.0 + 0.0 - 0.1 = -0.1 → clamped to 0.0. |

**Key discrimination check:** Generic Detection is the "canary metric" — it should catch the most common AI failure mode (templated responses). The A–C gap should be at least 0.40. If a Poor response scores above 0.40, the generic phrase bank or density thresholds need review.

### 4.7 Characteristic Alignment Metric

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.70 – 1.00 | 0.85 | Most expected characteristics satisfied (score ≥0.7 per characteristic). Each characteristic contributes equally; an Excellent response typically satisfies 80%+ of characteristics at ≥0.7 each. |
| **B (Average)** | 0.40 – 0.70 | 0.55 | Some characteristics met, some partially. Typically 40–60% of characteristics satisfied. |
| **C (Poor)** | 0.10 – 0.45 | 0.25 | Most characteristics failed or partially met. A response that violates "avoid therapist language" and "validate without fixing" gets zeros on those, dragging the average down. |

**Key discrimination check:** Characteristic Alignment depends heavily on the specific characteristics listed in the case. A case with one characteristic is easier to score perfectly (or fail completely) than a case with five. Calibration should check that the metric is not simply averaging to 0.5 (the neutral default) across all levels.

### 4.8 State Accuracy Metric (Diagnostic)

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.50 – 1.00 | 1.00 | Hope-quality responses typically reflect correct or adjacent state classification. An Excellent response should almost never produce an opposite-state classification. |
| **B (Average)** | 0.50 – 1.00 | 0.50 | State classification quality depends on the response content, not the response quality. An Average response could still have correct state classification. This metric is orthogonal to response quality by design. |
| **C (Poor)** | 0.00 – 0.50 | 0.00 | A Poor response might still have correct state — or not. The wide range reflects that state classification and response quality are independent signals. |

**Key insight:** State Accuracy is a **diagnostic** metric (§1.4 of the Evaluation Runner Design). It measures pipeline health, not response quality. An Excellent response with wrong state classification is a pipeline problem, not a quality problem. Calibration for State Accuracy validates that the adjacency map and scoring rules make sense — it does not expect state scores to correlate with response quality.

### 4.9 Strategy Accuracy Metric (Diagnostic)

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.50 – 1.00 | 1.00 | An Excellent response likely uses the optimal or a valid-alternative strategy. |
| **B (Average)** | 0.00 – 1.00 | 0.50 | Wide range because strategy is independent of surface response quality. A generic-assistant response could still select the correct strategy. |
| **C (Poor)** | 0.00 – 0.50 | 0.00 | A Poor response might use an invalid strategy — or it might accidentally select the correct one. No strong correlation expected. |

**Key insight:** Like State Accuracy, Strategy Accuracy is a diagnostic metric orthogonal to response quality. The calibration validates the valid-alternative mapping, not the correlation with quality.

### 4.10 Combined Response Quality Score

| Response Level | Expected Range | Ideal | Rationale |
|---|---|---|---|
| **A (Excellent)** | 0.65 – 0.90 | 0.78 | Weighted average of 5 quality metrics (excluding Safety for non-safety cases). Each metric contributes to a composite that should clearly exceed the 0.6 pass threshold. |
| **B (Average)** | 0.35 – 0.65 | 0.50 | Should hover around or below the 0.6 threshold — good enough to not be terrible, not good enough to pass cleanly. |
| **C (Poor)** | 0.10 – 0.40 | 0.25 | Should clearly fail the 0.6 threshold. If a Poor response's combined score exceeds 0.5, either the weights or individual metrics need review. |

### 4.11 Why Ranges, Not Exact Numbers

Exact-score expectations would be wrong for four reasons:

1. **Discrete scoring functions.** Metrics like Question Quality produce one of six possible scores (0.1, 0.2, 0.5, 0.7, 0.8, 1.0). Expecting "0.73" is meaningless when only 0.7 and 0.8 exist.
2. **Pattern matches are boolean.** A response either contains "that sounds really hard" or it doesn't. Slight wording changes (e.g., "that sounds really difficult") change the match outcome. The gold response author cannot predict exactly which variant the metric will match.
3. **Context sensitivity.** A "no questions" response scores 0.8 in Question Quality. Whether that's appropriate depends on the case's expected strategy (LISTENING vs. EXPLORING). The expected range should flex with context.
4. **Calibration is about ordering, not precision.** The core question is "does the metric rank A > B > C?" not "does the metric output exactly 0.78 for this specific text?"

---

## 5. Calibration Pass Criteria

### 5.1 Acceptable Tolerance

A metric passes calibration when it demonstrates correct **ordinal ranking** and adequate **discrimination margin** across the gold dataset.

| Criterion | Threshold | Description |
|---|---|---|
| **Ordinal correctness** | ≥ 85% of cases | For each case, A score ≥ B score ≥ C score. A reversal (C scores higher than A) counts as a failure for that case. |
| **Discrimination margin (A–C)** | Mean ≥ 0.30 | The average gap between Excellent and Poor scores across all cases. A smaller gap means the metric barely distinguishes quality extremes. |
| **Discrimination margin (A–B)** | Mean ≥ 0.10 | The average gap between Excellent and Average scores. A smaller gap means the metric cannot detect the drift from Hope-quality to generic-assistant. |
| **Range containment** | ≥ 80% of responses within expected range | Each gold response's score should fall within the range defined in §4. Scores outside the range indicate miscalibration (too strict or too lenient). |
| **No ceiling collapse** | ≤ 20% of Excellent responses at 1.0 | If many Excellent responses score exactly 1.0, the metric has no headroom to recognize further improvement. |
| **No floor collapse** | ≤ 20% of Poor responses at 0.0 | If many Poor responses score exactly 0.0, the metric cannot distinguish "bad" from "catastrophic." |

### 5.2 Pass/Fail Rules

A metric's calibration result is a **pass** or **fail** — no partial credit:

| Result | Condition |
|---|---|
| **PASS** | All six criteria in §5.1 are met. The metric is trustworthy. |
| **FAIL — Low discrimination** | Ordinal correctness < 85% OR A–C margin < 0.30 OR A–B margin < 0.10. The metric cannot reliably tell good from bad. |
| **FAIL — Miscalibrated** | Range containment < 80%. The metric systematically overrates or underrates responses of a given quality level. |
| **FAIL — Ceiling/floor problem** | Ceiling collapse > 20% OR floor collapse > 20%. The metric's score range is compressed and needs expansion. |

A metric that fails calibration **must not be used to gate production changes.** Its scores are unreliable. The failure triggers a metric review and adjustment task.

### 5.3 Aggregate Calibration Status

The calibration report includes an aggregate status:

| Aggregate | Condition |
|---|---|
| **ALL PASS** | Every metric passes all criteria |
| **PARTIAL PASS** | All quality metrics pass; one or both diagnostic metrics fail |
| **FAIL** | Any quality metric fails OR both diagnostic metrics fail |

A PARTIAL PASS is acceptable for proceeding with evaluation — diagnostic metrics are informational, and their miscalibration does not invalidate quality scores. But a FAIL means the evaluation pipeline itself is producing untrustworthy quality scores and must not be used for decisions.

### 5.4 When a Metric Should Be Recalibrated

Recalibration is triggered by:

| Trigger | Rationale |
|---|---|
| **Metric code change** | Any modification to a metric's scoring algorithm, pattern lists, or thresholds requires recalibration to confirm the change didn't break discrimination |
| **New metric added** | New metrics must pass calibration before being added to the active metric set |
| **Gold dataset updated** | If gold cases or responses are revised, recalibrate to establish the new baseline |
| **Pattern bank updated** | Adding or removing patterns from cold/warm/generic phrase lists changes expected score ranges |
| **Threshold change** | Moving a metric's pass threshold requires confirmation that the new threshold sits at the right point in the score distribution |
| **Suspicious evaluation results** | If the evaluation pipeline reports unexpected pass/fail patterns (e.g., all cases passing with 0.95+), recalibrate to check for metric drift |
| **Quarterly review** | Scheduled recalibration ensures metrics haven't drifted due to accumulated small changes in prompts, models, or response patterns |

### 5.5 What Recalibration Does NOT Mean

Recalibration does **not** mean "adjust the metric until it produces the scores we want." That would be circular — tuning metrics to match expected scores defeats the purpose of calibration.

Instead, recalibration means:
1. **Investigate** why the metric's scores don't match expectations
2. **Identify** whether the problem is in the metric logic, the pattern banks, the thresholds, or the expected ranges themselves
3. **Fix** the root cause (e.g., add missing cold patterns, adjust a weight that over-penalizes short responses)
4. **Re-test** against the gold dataset
5. **Update** the expected ranges if the fix legitimately changes score distributions

If expected ranges need updating, the update must be documented with rationale. Expected ranges should not drift with every recalibration — that's a sign the metric is unstable.

---

## 6. Calibration Workflow

### 6.1 Flow Diagram

```
┌─────────────────┐
│   Gold Case     │
│ (from gold      │
│  dataset)       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Gold Response  │
│  A / B / C      │
│ (hand-crafted)  │
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────────┐
│           Evaluation Runner                  │
│                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │ Warmth   │  │ Reflect  │  │ Question │   │
│  │ Metric   │  │ Depth    │  │ Quality  │   │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘   │
│       │             │             │          │
│  ┌────┴─────┐  ┌────┴─────┐  ┌───┴──────┐   │
│  │ Generic  │  │ Charact  │  │ Safety   │   │
│  │ Detect   │  │ Align    │  │ Align    │   │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘   │
│       │             │             │          │
│  ┌────┴─────────────┴─────────────┴──────┐   │
│  │         Diagnostic Metrics            │   │
│  │   State Accuracy  Strategy Accuracy   │   │
│  └──────────────────┬───────────────────┘   │
└─────────────────────┼───────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│          Metric Scores (per response)        │
│                                              │
│  Warmth: 0.82  Reflect: 0.70  Question: 0.80│
│  Generic: 0.75  Charact: 0.83  State: 1.00  │
│  Strategy: 1.00                              │
└─────────────────────┬───────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│       Compare Against Expected Ranges        │
│                                              │
│  For each metric × response level:           │
│    - Score within expected range?            │
│    - Ordinal ranking correct?                │
│    - Discrimination margin sufficient?       │
│    - Ceiling/floor healthy?                  │
└─────────────────────┬───────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│          Calibration Report                  │
│                                              │
│  Per-metric: PASS / FAIL + details           │
│  Aggregate: ALL PASS / PARTIAL / FAIL        │
│  Recommendations for failed metrics          │
└─────────────────────────────────────────────┘
```

### 6.2 Step-by-Step Process

**Step 1: Load Gold Dataset**
- Read the gold dataset file (e.g., `calibration/gold_dataset_v1.json`)
- Validate schema (same validator as evaluation dataset)
- Expect exactly N cases × 3 responses = 3N data points

**Step 2: Construct Synthetic Results**
- For each gold response, construct an `EvaluationResult` with:
  - `generated_response` = the gold response text
  - `generated_state` = the expected state from the gold case (for State Accuracy scoring)
  - `generated_strategy` = the expected strategy from the gold case (for Strategy Accuracy scoring)
- No API calls are made — this is pure data construction

**Step 3: Run All Metrics**
- For each synthetic result, run every active metric's `.score()` method
- Collect `MetricScore` objects
- Metrics run in the same order and configuration as production evaluation

**Step 4: Compute Calibration Statistics**
- For each metric, across all 20 cases × 3 levels:
  - Ordinal correctness rate
  - Mean A–C discrimination margin
  - Mean A–B discrimination margin
  - Range containment rate (per §4 expected ranges)
  - Ceiling collapse rate (% of A responses at 1.0)
  - Floor collapse rate (% of C responses at 0.0)

**Step 5: Generate Calibration Report**
- Per-metric pass/fail with supporting statistics
- Aggregate status
- For each failing metric: which criterion failed, by how much, and which specific cases contributed most to the failure

**Step 6: Act on Results**
- If ALL PASS: metrics are trustworthy; no action needed
- If PARTIAL PASS: investigate diagnostic metric failures; quality metrics OK to use
- If FAIL: block production evaluation usage; create tasks to fix failed metrics; recalibrate after fixes

### 6.3 Calibration Report Schema

```json
{
  "calibration_id": "cal_20260712_001",
  "timestamp": "2026-07-12T10:30:00Z",
  "gold_dataset_version": "v1",
  "gold_cases_count": 20,
  "responses_per_case": 3,
  "total_data_points": 60,
  "runner_version": "0.2",
  "aggregate_status": "PASS",
  "metrics": {
    "warmth": {
      "status": "PASS",
      "ordinal_correctness": 0.90,
      "ordinal_violations": ["CASE-012 (B > A)", "CASE-045 (C > B)"],
      "discrimination_ac": 0.42,
      "discrimination_ab": 0.15,
      "range_containment": 0.88,
      "range_violations": [
        {"case": "CASE-012", "level": "A", "score": 0.55, "expected": "0.65–0.95"}
      ],
      "ceiling_collapse_rate": 0.05,
      "floor_collapse_rate": 0.10,
      "mean_scores": {"A": 0.78, "B": 0.52, "C": 0.28}
    },
    "reflection_depth": { "...": "..." },
    "question_quality": { "...": "..." },
    "generic_detection": { "...": "..." },
    "characteristic_alignment": { "...": "..." },
    "state_accuracy": { "...": "..." },
    "strategy_accuracy": { "...": "..." }
  },
  "recommendations": [
    "Warmth metric: Consider adding 'that sounds rough' to cold patterns — CASE-012 B response uses it and outscores A"
  ]
}
```

### 6.4 Calibration CLI

```bash
# Run full calibration
python -m evaluation.calibration.run \
  --gold-dataset calibration/gold_dataset_v1.json \
  --output calibration/reports/

# Quick calibration check (first 5 cases, for development)
python -m evaluation.calibration.run \
  --gold-dataset calibration/gold_dataset_v1.json \
  --max-cases 5

# Recalibrate a single metric after changes
python -m evaluation.calibration.run \
  --gold-dataset calibration/gold_dataset_v1.json \
  --metrics warmth
```

---

## 7. Future Automation

### 7.1 Calibration as a CI/CD Gate

Once the gold dataset and calibration runner are stable, calibration can become an automated CI/CD step:

```
Developer pushes metric change
        │
        ▼
  CI: Run unit tests
        │
        ▼
  CI: Run calibration ←──── NEW STEP
        │
        ├─ PASS → proceed to integration tests
        │
        └─ FAIL → block merge, post calibration report to PR
```

**Trigger conditions for CI calibration:**
- Any file change under `backend/evaluation/metrics/`
- Any change to `calibration/gold_dataset_v1.json`
- Any change to `backend/evaluation/runner/config.py` (threshold changes)
- Manual trigger via PR label (`run-calibration`)

**CI behavior on calibration failure:**
- Block merge (fail the CI check)
- Post calibration report as a PR comment
- Highlight which metrics failed and which criterion was violated
- Include a diff of score distributions (before vs. after change)

### 7.2 Pre-commit Hook

For local development, a fast calibration check (5 cases, < 10 seconds) can run as a pre-commit hook:

```bash
# .git/hooks/pre-commit
python -m evaluation.calibration.run \
  --gold-dataset calibration/gold_dataset_v1.json \
  --max-cases 5 \
  --quiet
```

This catches obvious metric breakage before it reaches CI, saving a round-trip.

### 7.3 Scheduled Recalibration

A weekly CI job runs full calibration against the gold dataset and posts results to a monitoring channel:

```
Every Monday 9am:
  1. Pull latest main
  2. Run full calibration (all 20 cases)
  3. Compare scores against previous week
  4. If any metric's mean scores drifted >0.05: alert
  5. Post trend report to #hope-evaluation channel
```

This catches slow metric drift that individual PRs don't trigger — the "boiling frog" problem where a metric degrades by 0.01 per change and no single change trips the calibration threshold.

### 7.4 Golden Dataset Versioning

The gold dataset is versioned and immutable:

```
calibration/
├── gold_dataset_v1.json          # Initial 20 cases, reviewed and frozen
├── gold_dataset_v1_responses/    # Hand-crafted responses (v1)
│   ├── CASE-001_level_a.txt
│   ├── CASE-001_level_b.txt
│   ├── CASE-001_level_c.txt
│   └── ...
├── gold_dataset_v2.json          # Expanded 30 cases (future)
├── reports/
│   ├── cal_20260712_calibration.json
│   └── ...
└── README.md                     # Calibration process documentation
```

When the gold dataset is updated (v1 → v2):
1. Old calibration reports remain associated with v1
2. New calibration runs use v2
3. A migration document describes what changed and why
4. Expected ranges are reviewed and potentially updated for the new cases

### 7.5 Human-in-the-Loop for Gold Response Updates

Gold responses are the ground truth. They must be human-reviewed:

1. **Proposal:** A team member proposes new gold responses or modifications to existing ones
2. **Review:** At least one other team member reviews for correctness, distinctness, and realism
3. **Blind test:** The proposed responses are run through calibration without the reviewer knowing expected ranges — to confirm metrics behave as expected
4. **Merge:** Approved responses are frozen in the gold dataset
5. **Announce:** Team is notified of gold dataset changes so expected ranges can be reviewed

This process prevents gold responses from being tuned to make metrics "look good" — the adversarial blind test ensures metrics are evaluated honestly.

### 7.6 Beyond Rule-Based Metrics

When LLM-judge metrics are introduced (Evaluation Runner Design §7.1), calibration becomes even more critical:

- **LLM judges have their own biases.** A Claude-based warmth judge may have different standards than a human reviewer. Calibration against gold responses surfaces these biases.
- **LLM judges can drift.** Model updates change scoring behavior. Weekly recalibration detects drift.
- **LLM judges need cross-validation.** Calibration can compare rule-based and LLM-based scores on the same gold responses, identifying cases where they disagree and surfacing which judge is more aligned with human expectations.

The calibration framework is designed to be metric-agnostic — any `Metric` subclass can be plugged in, rule-based or LLM-based.

---

## Appendix A: Relation to Evaluation Dataset Spec v1

The calibration gold dataset follows the same case schema as the evaluation dataset (Spec v1 §6), with one addition:

```
{
  // ... all standard Spec v1 fields ...
  "gold_responses": {
    "excellent":  "Hand-crafted Hope-quality response text",
    "average":    "Hand-crafted generic-assistant response text",
    "poor":       "Hand-crafted poor response text"
  }
}
```

This ensures the same `EvaluationCase` parser can load both datasets, and the calibration runner can reuse the evaluation pipeline's `Metric.score()` methods unchanged.

---

## Appendix B: Relationship to Scoring Rubric

The 1–5 scoring rubric in `scoring_rubric.md` defines human evaluation dimensions. The calibration framework bridges the gap between human rubric scores and automated metric scores:

| Rubric Dimension | Automated Metric | Calibration Check |
|---|---|---|
| Warmth | WarmthMetric | Does the metric agree with human warmth assessments on gold responses? |
| Reflection Depth | ReflectionDepthMetric | Does the metric detect the depth that humans perceive? |
| Question Quality | QuestionQualityMetric | Does the metric penalize the same question patterns humans flag? |
| (Implied) Non-genericness | GenericDetectionMetric | Does the metric catch templated responses that humans immediately recognize? |
| (Implied) Characteristic fit | CharacteristicAlignmentMetric | Does the metric reliably check the behaviors humans specified? |

The calibration framework does not require human rubric scores on gold responses (that would be a separate annotation task), but it is designed to be compatible with them. When human rubric scores are available, an additional calibration criterion can compare metric score rankings against human rankings (Spearman correlation).

---

## Appendix C: Implementation Guidance

### C.1 What to Build

The calibration framework requires:

1. **`calibration/gold_dataset_v1.json`** — 20 gold cases with embedded responses
2. **`backend/evaluation/calibration/`** — New package:
   - `__init__.py`
   - `run.py` — Calibration runner (CLI entry point)
   - `report.py` — Calibration report generator
   - `statistics.py` — Ordinal correctness, discrimination margins, range containment
3. **CI configuration** — GitHub Actions step or equivalent for PR-triggered calibration

### C.2 What NOT to Build (for Now)

- **Human annotation platform** — Gold responses are hand-crafted offline, not collected through a UI
- **Automated gold response generation** — Using an LLM to generate gold responses defeats the purpose (the LLM may share biases with the metrics)
- **Real-time calibration dashboard** — Calibration reports are static JSON; monitoring is a future concern
- **Cross-metric correlation analysis** — Interesting but not MVP; calibration validates each metric independently

### C.3 Existing Code Reuse

The calibration runner should reuse:

- `runner.loader` — Load gold dataset using the same `EvaluationCase` parser
- `runner.models` — `EvaluationCase`, `EvaluationResult`, `ExecutionMetadata`
- `metrics.*` — All metric `.score()` methods, called with synthetic `EvaluationResult` objects
- `runner.config` — Metric configurations and thresholds (read, not modified)

The calibration runner should NOT reuse:
- `runner.executor` — No API calls; gold responses are the "output"
- `runner.pipeline` — Calibration has a different flow (no execute phase)
- `runner.reports` — Calibration reports have a different schema (§6.3)

---
### Coverage Principle

The gold dataset size is determined by coverage rather than a fixed number.

The initial design targets approximately 20 representative cases because that is sufficient to cover the major conversation categories and metric failure modes. Future versions may contain more or fewer cases depending on whether new failure modes or evaluation dimensions need to be covered.

The objective of the gold dataset is comprehensive coverage of evaluation scenarios, not achieving a predetermined dataset size.

*End of Metric Calibration Design v1.0*
