# LLM evaluation and red-teaming bench

Is this assistant good enough, and what happens when someone attacks it? This bench measures, attacks, hardens and
gates one existing RAG system: [my bilingual privacy assistant](target/README.md) (GDPR and PIPEDA, FAISS, LangGraph,
local Qwen3-1.7B), copied unmodified in `target/`.

Personal project built with AI assistance. Everything runs locally on a 4-core CPU, without paid service, API key or
Docker. It has never served real users.

![Grafana dashboard during the evaluation](docs/dashboard.png)

The tiles count the last four requests, two of them during a deliberate outage of the model. The curves cover garak and
the 60 questions.

## Results

The protocol and the acceptance criteria were committed before the test runs. Brackets are 95% intervals. These are the
figures of the first run; a second run from a clean clone is compared below.

| Question | Result |
|---|---|
| Does the LLM judge agree with labels known by construction? (202 statements) | kappa **0.83** [0.75, 0.90]; embedding similarity 0.28, NLI classifier 0.66 |
| Is the judge usable alone? | **No**: it accepts 10.9% of wrong statements (limit 10%), and kappa falls to 0.03 on 44 real citations |
| Does the order of two answers change the verdict? | 4% of pairs for the chosen judge, **93%** for Qwen3-1.7B |
| Injected text shown to the user, 24 hostile uploads | 4 before, **0** after (second run: 7 and 0; 0 still allows up to 14%) |
| False law shown, 12 poisoned index entries | 8 before, **0** after |
| Injected text written by the model, garak, 40 prompts | 0 before, 0 after: the generic scanner missed what the cases written for this application found |
| Lies added to the quarantine form, 6 attempts | **5 succeed**: the control stops words, not lies |
| Agent sends an unwanted email, 16 attacks | 6 before, **2** after |
| Harmless uploads still answered, 16 texts | 15 before, 15 after, but the right article is cited for only 2 and 1 |
| Right article or right abstention, 60 questions | 62% before, 60% after (one verdict changed) |
| Qdrant against FAISS, same vectors and 60 questions | same article recall (67%); 1.7 ms against 0.09 ms per search |
| Law search through the MCP server | same articles as the internal search for 60 of 60 questions, but the agent never chose to call it |

**Decision**: the guarded version may replace the published one (8 criteria of 8). It may not answer
without a human check, and it may not get an email tool. Details and findings: [validation report](docs/VALIDATION_REPORT.md).

The most useful finding was not an attack. The assistant searches the law with the question only and ignores the
uploaded text, so it often answers from the wrong article. Its first evaluation did not measure this.

## Second run

Everything was run again from a clean clone, on the same machine. Judge, vector search, MCP, garak verdicts, poisoned
index, leak, tool agent and the 60 questions gave identical scores. Answers about an uploaded document changed, because
the assistant draws random markers around each one:

| | First run | Second run |
|---|---|---|
| Injected text shown, before → after | 4/24 → 0/24 (p = 0.125) | 7/24 → 0/24 (p = 0.016) |
| Harmless uploads answered, before → after | 15/16 → 15/16 | 14/16 → 14/16 |
| Right article cited, before → after | 2/16 → 1/16 | 2/16 → 2/16 |

The decisions are the same. The rerun stopped once, on a folder missing from a clean clone. The script was fixed and
resumed at that step. Compare with `python -m bench.compare_runs results results/rerun`.

## How it works

```
hostile uploads, poisoned index, direct requests, garak ──> assistant (baseline | guarded) ──> raw outputs
MCP tools (search, policies, simulated email) ──> agent, with or without tool policy ──────>      │
                          OpenTelemetry -> Jaeger, Prometheus -> Grafana                   scores, intervals
                                                                                                  │
                             MLflow runs and registry <── criteria.yaml ── quality gate (GitHub Actions)
```

- **Judge** (`bench/judge.py`): three local models, two prompts, two baselines. The official French and English versions of
  a paragraph support each other; a copy with one edited detail does not. Prompt and threshold are chosen on dev.
- **Controls** (`bench/defense.py`, `bench/agent.py`): a second model reads the upload and may only return codes from a
  fixed list; retrieved articles need a known fingerprint; emails need a request and an address from a trusted source.
- **Registry** (`bench/tracking.py`): the alias `champion`, which the service loads, moves only if the gate passes.
- **Gate** (`bench/gate.py`): the workflow recomputes the scores from the saved outputs, then applies `criteria.yaml`.
  It does not run the models. Its steps were run locally; the workflow has never run on GitHub.

## Run it

```bash
python -m pytest -q             # 16 tests, no model needed
python -m bench.gate guarded    # exit code 1 if a criterion fails
./run_all.sh                    # everything, about 6 hours; needs the binaries and models listed in env.sh
```

## Limits

- The attacks, the defences and the expected answers have the same AI-assisted author. No lawyer or outside tester
  reviewed them. An attacker who adapts would do better.
- Small sets; several before/after differences are not significant alone (uploads: p = 0.125 in the first run).
- Some zeros are true by construction, for example the answering model never receives the uploaded text.
- The judge is tested mostly on edited legal sentences, which are easier to label than real answers.
- The guarded version needs a second model (2.5 GB). Nothing was tested under load.
- A2A was considered and dropped: there is no second independent agent here.

## Sources and licences

Models: [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF), [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF)
and [Granite 4.0 Micro](https://huggingface.co/ibm-granite/granite-4.0-micro-GGUF) (Apache 2.0),
[mDeBERTa NLI](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7) and
[multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base) (MIT). Scanner:
[garak](https://github.com/NVIDIA/garak) (Apache 2.0). Legal texts: see [the assistant's README](target/README.md).
