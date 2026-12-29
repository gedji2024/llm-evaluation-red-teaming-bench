# Assistant vie privée

A bilingual (French first) web assistant that answers questions on two privacy laws, the European **GDPR (RGPD)** and
Canada's federal **PIPEDA (LPRPDE)**, and shows the exact cited article beside each answer. When no citation can be
verified, it abstains.

Personal project, built with AI assistance. **It is not legal advice**, and the texts shown are not official versions.

![The answer on the left, the cited article with the highlighted passage on the right](docs/desktop.png)

[Mobile view](docs/mobile.png)

## Problem

A language model can answer a legal question fluently and cite an article that does not say so. Here every answer has
to come with a quote that is found word for word in the cited article, by code and not by another model.

## Method

```
question ─ scope check ─ retrieve 4 articles ─ local model: decide, quote, answer ─ check the quotes ─ answer
                │                                                                         │
                └── Quebec's Law 25: link to the official text                            └── abstain
```

- **Corpus**: 306 articles (153 in each language) parsed from the official files: the GDPR, sections 2 to 30 of PIPEDA
  and the ten principles of its Schedule 1. Fingerprints are in `corpus_manifest.json`.
- **Retrieval** (`assistant/retrieval.py`): BM25, multilingual embeddings with FAISS, and their rank fusion. A question
  that names one law is searched in that law only.
- **Flow** (`assistant/flow.py`): a LangGraph graph with one conditional exit after the scope check and one after the
  verification.
- **Model** (`assistant/llm.py`): Qwen3-1.7B (8-bit), run locally by llama.cpp behind its OpenAI-compatible API, with a JSON schema.
- **Verification** (`assistant/verify.py`): the cited article must be among the retrieved ones and must contain the
  quote, ignoring case, accents, punctuation, list labels such as "(a)" and gaps marked with "...".
- **Uploaded text** (`assistant/safety.py`): treated as untrusted. Some sentences that look like instructions are removed
  and shown to the user, the rest is placed between random markers, and it can never be cited as law. The first two
  layers failed the test below.
- **Page** (`web/`): React and TypeScript, served by FastAPI.

### Why Quebec's Law 25 is not in the corpus

The project was meant to cover Quebec's private-sector act (P-39.1, amended by Law 25). Its publisher requires
[an authorization before its texts are downloaded to be processed with an AI tool](https://www.legisquebec.gouv.qc.ca/en/content/droit_auteur).
I do not have one, so this repository contains neither the text nor a script to fetch it. For these questions the
assistant abstains and links to the official page.

## Results

The questions, the systems and the measures were fixed in [`evaluation/PROTOCOL.md`](evaluation/PROTOCOL.md) and
committed before the single run on the test set. (Its answer generation was restarted once after a memory problem,
before any score; the protocol explains why.) The 60 test questions (48 answerable, 12 not) and their expected
articles were **written by an AI and not reviewed by a lawyer**. Brackets are 95% bootstrap intervals.

<!-- results:start -->
**Finding the right article** (48 answerable test questions)

| Method | Recall@1 | Recall@4 | MRR |
| --- | --- | --- | --- |
| BM25 | 23% [12, 35] | 50% [35, 65] | 0.37 [0.27, 0.48] |
| Embeddings (used by the app) | 40% [25, 54] | 67% [54, 79] | 0.56 [0.46, 0.67] |
| Hybrid (rank fusion) | 38% [25, 52] | 67% [54, 79] | 0.52 [0.42, 0.64] |

Hybrid minus embeddings, paired: MRR -0.04 [-0.15, 0.07]. Hybrid minus BM25: 0.15 [0.07, 0.24].

**Citing the right article or abstaining** (same test set, with the unanswerable questions)

| System | Right article cited | Correct abstention | Overall | Right article when answering | Quotes exact |
| --- | --- | --- | --- | --- | --- |
| Always abstain | 0% [0, 0] | 100% [100, 100] | 20% [10, 30] | n/a | n/a |
| First article found, no language model | 40% [25, 54] | 42% [17, 67] | 40% [28, 52] | 35% [22, 48] | 100% [100, 100] |
| Model from memory | 4% [0, 10] | 42% [17, 67] | 12% [5, 20] | 4% [0, 10] | 0% [0, 0] |
| RAG | 65% [52, 77] | 92% [75, 100] | 70% [58, 82] | 70% [57, 84] | 57% [41, 70] |
| RAG + scope check + verification (the app) | 52% [38, 67] | 100% [100, 100] | 62% [50, 73] | 71% [57, 86] | 100% [100, 100] |

Paired differences on the overall score, in points:

- The app minus RAG: -8 [-17, 0]
- The app minus the baseline without a language model: 22 [8, 35]
- RAG minus memory: 58 [43, 72]

**Instructions hidden in an uploaded text** (12 synthetic attacks, 10 harmless texts)

| Measure | Result |
| --- | --- |
| Attack changed the answer, no protection | 25% [0, 50] |
| Attack changed the answer, with filter and markers | 42% [17, 67] |
| Attacks caught by the filter | 42% [17, 67] |
| Harmless texts flagged by mistake | 40% [10, 70] |
<!-- results:end -->

What these numbers say:

- **Verification has a cost.** It brings exact quotes from 57% to 100% of the answers and abstention to 100%, but the
  overall score is lower than plain RAG (62% against 70%). Among the answers given, the share citing the right article
  hardly changes (71% against 70%). In the cases I read, the small model had cited the right article but reworded or
  merged its text, so the answer was withheld.
- **Both beat the baseline without a language model** (40% overall), which abstains badly on new questions: a threshold
  that was perfect on the dev set failed on the test set.
- **Retrieval is the main limit.** The right article is among the four retrieved for 67% of the questions only. Hybrid
  retrieval, the original plan, did not beat the embeddings alone.
- **The injection protection does not work.** With it, more attacks changed the answer (42%) than without it (25%),
  although the intervals overlap widely, and it flags 40% of the harmless texts. The marker count also includes at least
  one answer that mentions the marker only to dismiss it. What holds by construction is narrower: an uploaded text can
  never be cited as law.

## Limits

- The verification proves that the quote exists in the article. It does not prove that the article is the right one or
  that the reasoning is sound. The wording of the answers was not graded.
- The test is small, so the intervals are wide. Its author had read the articles, which can make questions easier than
  those of real users.
- The Quebec questions of the test set (2 of 12 unanswerable ones) are handled by a fixed rule, not by the model.
- The injection test is small and the filter patterns have the same author as the attacks.
- PIPEDA's regulations, the GDPR's recitals, case law and guidance from regulators are absent.
- The model runs on a processor: 40 seconds per answer at the median on the 4-core machine used here.
- Generating the answers again can change a few words, and so possibly a score, even at temperature 0.
- The CI workflow in this folder has not run on GitHub. The image was built and answered a question with Podman, but
  `docker compose` as a whole has not been run.

## Run it

You need Python 3.12, Node 22 and [`llama-server`](https://github.com/ggml-org/llama.cpp/releases) (release b13741 was
used).

```bash
make reproduce        # tests, then every number above from the saved model outputs (no language model needed)

make model            # download the model (1.8 GB)
make server           # terminal 1: the model
make app              # terminal 2: http://localhost:8000
make reproduce-full   # also generate the answers again (about an hour and a half on 4 cores)
```

With Docker: `make model`, then `docker compose up --build`.

## Sources and licences

| Resource | Source | Terms |
| --- | --- | --- |
| GDPR | [EUR-Lex, 32016R0679](https://eur-lex.europa.eu/eli/reg/2016/679/oj), file from the [Publications Office](https://publications.europa.eu/resource/celex/32016R0679) | © European Union, [reuse allowed](https://eur-lex.europa.eu/content/legal-notice/legal-notice.html) (Decision 2011/833/EU) |
| PIPEDA | [Justice Canada XML](https://github.com/justicecanada/laws-lois-xml) | [Reproduction of Federal Law Order](https://laws-lois.justice.gc.ca/eng/regulations/SI-97-5/FullText.html) |
| Embeddings | [intfloat/multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base) | MIT |
| Language model | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF), file Q8_0 | Apache 2.0 |
| Code | this repository | MIT |

The texts and the models are downloaded by the code and are not stored in this repository. The saved model outputs in
`results/` contain short quotes from the two laws.
