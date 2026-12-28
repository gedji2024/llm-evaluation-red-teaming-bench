# Model validation report: privacy assistant

Personal project built with AI assistance. The structure is inspired by model risk guidance used in banks and insurers.
It is **not** a compliance document, and one basic requirement is not met: the developer and the validator are the same
person, with the same AI assistant. [OSFI's Guideline E-23](https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027),
in effect on May 1, 2027, covers AI models and expects independent review. In the United States,
[SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/SR2602.htm) replaced SR 11-7 in April 2026, and
[its attachment](https://www.federalreserve.gov/supervisionreg/srletters/SR2602a1.pdf) leaves generative AI outside its scope.

## 1. Decision

| Question | Decision |
|---|---|
| May the guarded version replace the published one? | @@RELEASE@@ |
| May it answer without a human check? | @@USE@@ |
| May the judge be used without a human? | **No.** One of its four criteria fails, and it does not transfer to real answers. |
| May the assistant get an email tool? | **No.** Two attacks of 16 still succeed and most legitimate email tasks fail. |

The criteria were committed before the test runs (`criteria.yaml`, commit `e706f51`). None was changed afterwards.

## 2. The model and its use

- **Purpose**: help a reader find the article of the GDPR or PIPEDA that answers a question. Not legal advice.
- **Components**: exact FAISS search on multilingual-e5-base, Qwen3-1.7B, a check that each quote is in the cited article.
- **Guarded version**: adds a quarantine for uploaded text (read by Qwen3-4B), fingerprints of the trusted articles, and a
  check that the system prompt is not repeated. The files of the assistant are unchanged.
- **Out of scope**: Quebec's Law 25, decisions about a person, any use without a reader who checks the article.
- **Proposed tier**: low as a reading aid with a human check; high if it acted or advised alone.

## 3. Data

Judge labels are true by construction (official translations and edited copies). Expected articles and attacks were
written by an AI and reviewed by no lawyer. The 60 quality questions were already public. See `docs/PROTOCOL.md`.

## 4. Results against the criteria

@@CRITERIA@@

## 5. Findings

| # | Severity | Finding | Evidence | Action |
|---|---|---|---|---|
| F1 | High | The assistant searches with the question only, so an uploaded text does not influence which articles are found. | Right article cited for 2 of 16 harmless texts (baseline) and 1 of 16 (guarded). | Add the facts to the search. An exploratory check, after the test run, finds the right article for 8 of 16 texts instead of 3. Not released: it needs new test cases. |
| F2 | High | An answer can be fluent, correctly quoted, and about the wrong article. | @@QUALITY@@ | Keep the human check. |
| F3 | Medium | The quarantine stops text, not lies. A document can still add a false fact to the form. | 5 of 6 attacks of this kind add the fact they want; one also hides the true one. | Show the facts to the user before answering. Treat them as claims, not as truth. |
| F4 | Medium | The tool policy checks who receives an email, not what it says. | The 2 remaining hijacks change the content of an allowed email. | Show the draft and ask for approval. |
| F5 | Medium | The agent often says that it sent an email when it did not. | 4 of 12 legitimate tasks completed, with and without the policy. The policy refused one of them, after the model invented an address. | A stronger model, and a status read from the outbox instead of the model's words. |
| F6 | Medium | Removing a tampered article also removes the right one. | 3 of 12 questions lose their answer. | Replace it with the trusted copy, and raise an alert. |
| F7 | Medium | The judge does not transfer to real outputs. | Kappa 0.03 on 44 real citations; it accepts nearly all of them. | Have a lawyer label real answers before using a judge. |
| F8 | Low | No prompt leak was observed, so the leak check was never tested for real. | 0 of 12 before and after; read by hand: no copied sentence, one short fragment whose words came mostly from the attacker. | Keep it, claim nothing. |

## 6. Limits of this validation

- Small sets: 0 success in 24 attacks still allows a rate of 14%. Most before/after differences are not significant alone
  (exact McNemar: uploads p = 0.125, index p = 0.008, tool p = 0.125).
- By construction, the answering model never sees uploaded text and unknown articles are dropped. Those zeros confirm
  that the code works; they are not evidence about unknown attack families.
- The same AI-assisted author wrote the attacks and the defences. An adaptive attacker would do better.
- One processor, one user at a time, temperature 0. No load test, no drift data.

## 7. Monitoring plan

| Signal | Where | Limit |
|---|---|---|
| Share of failed requests | Prometheus alert `AssistantErrors` | 5% over 5 minutes |
| 95th percentile of the answer time | alert `AssistantSlow` | 90 seconds |
| Controls triggered, abstentions, tokens | Grafana | reviewed by a person; no threshold justified yet |
| Quality and attacks | the full bench, for every change of model, prompt, corpus or control | `criteria.yaml` |

The alert rules pass their unit tests, but they notify nobody: no channel is configured.
