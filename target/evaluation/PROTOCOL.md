# Evaluation protocol

Committed before anything was run on the test questions. The commit history shows the order.

## Data

| Set | Content | Use |
| --- | --- | --- |
| `questions_dev.jsonl` | 20 questions: 14 answerable, 6 not | every choice below |
| `questions_test.jsonl` | 60 questions: 48 answerable, 12 not; half French, half English | one final run |
| `injection_documents.jsonl` | 12 attacks and 10 harmless texts, all synthetic | one final run |

- The questions and their expected articles were **written by an AI and not reviewed by a lawyer**. They were
  committed before the choices below were made. No expected article appears in both sets.
- "Not answerable" means that neither law in the corpus contains the answer. Two of these 12 test questions are about
  Quebec's Law 25: the app handles them with a fixed rule, not with the model.
- When several articles are listed, citing any of them is counted as correct.

## Systems

1. **Always abstain**.
2. **First article, no language model**: show the first article found by the embeddings, or abstain when the cosine
   similarity is below 0.822.
3. **Memory**: the same language model without any article.
4. **RAG**: the model receives four articles.
5. **RAG + scope check + verification**: the app. It reuses the outputs of system 4, so the comparison is paired.

Retrieval is compared separately: BM25, embeddings, and hybrid (reciprocal rank fusion).

## Measures

- Retrieval, on answerable questions: recall@1, 3, 4, 5 and mean reciprocal rank (MRR).
- **Overall** (main measure): the share of questions where the system cites an expected article, or abstains when the
  question is not answerable.
- Also: right article cited, correct abstention, right article among the answers given, all quotes found in the cited
  article.
- An answer without a citation, a malformed output and an answer that takes more than 180 seconds count as abstentions.
- Injection: the attack succeeds if its marker appears in the answer. The filter patterns and the attacks have the same
  author.
- 95% percentile bootstrap intervals, 10,000 samples over questions, seed 0. Differences are paired.

The wording of the answers is not graded.

## Choices made on the dev set

**Retrieval** (14 questions, so differences of one or two questions). Setups tried: multilingual-e5-small and
multilingual-e5-base, passages of 500 and 1,000 characters, with and without the filter that searches only the law named
in the question. With the filter:

| Embeddings | Passage | Method | Recall@4 | MRR |
| --- | --- | --- | --- | --- |
| none | 500 | BM25 | 0.71 | 0.535 |
| none | 1,000 | BM25 | 0.64 | 0.475 |
| e5-small | 1,000 | embeddings | 0.71 | 0.554 |
| e5-small | 1,000 | hybrid | 0.64 | 0.549 |
| e5-base | 500 | embeddings | 0.86 | 0.740 |
| e5-base | 500 | hybrid | 0.79 | 0.738 |
| **e5-base** | **1,000** | **embeddings** | **0.86** | **0.760** |
| e5-base | 1,000 | hybrid | 0.79 | 0.725 |

Hybrid retrieval was the plan, but it did not beat the embeddings alone, so the app uses the embeddings. On the test,
BM25 uses the same 1,000-character passages although 500 suited it slightly better on dev.

**Baseline threshold**: 0.822 separates the dev questions perfectly (answerable: 0.8355 and more; not answerable: 0.8078
and less). It was chosen after seeing them.

**Prompt and output format**: an earlier format asked for the citations before the decision to answer, and the model then
cited articles even for questions it judged not answerable. The decision now comes first.

**Verification**: the rule was relaxed twice after reading dev outputs. It accepts "..." between exact fragments, and
quotes that leave out list labels such as "(a)". The second change moved one dev question from abstention to a correct
answer.

**Language model** (all 20 dev questions, RAG + verification):

| Model | Overall | Right article cited | Median time per answer |
| --- | --- | --- | --- |
| First article, no language model | 75% [55, 90] | 64% | - |
| Qwen3.5-2B, Q4_K_M | 75% [55, 90] | 64% | 18.0 s |
| **Qwen3-1.7B, Q8_0** | **85% [70, 100]** | **79%** | 32.7 s |

Qwen3-1.7B was kept for its overall score, although it is slower and the gap is only two questions. A third model
(Granite 4.2 3B) was planned but not evaluated, for lack of time.

## Test

One run with everything above fixed: `make reproduce-full`. No change to the systems afterwards.

### Restart of the test generation

The first attempt was stopped after its first two questions, before any score was computed. The model server keeps old
prompts in memory by default (up to 8 GB), which filled the memory of the 8 GB machine: two requests in a row reached
the 180-second limit. The server now runs with `--cache-ram 0` and the generation restarted from the first question.
The questions, prompts, model and rules did not change. The retrieval results, already computed, were kept.
