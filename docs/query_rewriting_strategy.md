# Conversation Query Rewriting Strategy

## Design

`QueryRewriter` uses a rule-first approach and consumes only the sanitized recent conversation. It uses prior user questions to resolve references; prior assistant answers are not used as financial evidence. Rewritten questions always trigger fresh hybrid retrieval using the Phase 7B E1 candidate pool and validation path.

Rule cases include:

| Prior user topic | Follow-up | Standalone retrieval question |
|---|---|---|
| Personal-loan foreclosure charges | What about after 24 months? | What are the personal loan foreclosure charges after 24 months |
| Luxe annual fee | And Metal? | What is the annual fee for the Metal credit card? |
| KYC documents | Is Aadhaar accepted? | Is Aadhaar accepted as a document for FinBase KYC verification? |

Pending clarification response `Metal` reconstructs the prior annual-fee question for the Metal card. Topic changes clear pending clarification. Unresolved pronouns request clarification rather than inventing an entity.

Selective Gemini fallback is opt-in (`SELECTIVE_LLM_REWRITING_ENABLED=false` by default), is only attempted for unresolved follow-up forms, returns only a rewritten query, and rejects added numeric conditions not present in the user conversation. It does not generate financial answers. This fallback was not live-benchmarked; no extra Gemini request was made for the rewrite comparison.

## Measured development comparison

On three rule-addressable follow-ups, the no-memory/no-rewrite condition preserved the short follow-up and resolved **0/3** standalone retrieval queries. Rule-based rewriting resolved **3/3**. This is a tiny deterministic rewrite test, not an answer-accuracy claim. Selective Gemini fallback: not measured.

## Budgets and trust

Memory keeps at most six recent messages and estimates against an 800-token conversation budget. The E1 financial evidence budget remains 1,500 tokens, independently. History is explicitly marked untrusted in the Gemini prompt. Actual usage comes from Gemini response metadata; memory estimates are identified separately.
