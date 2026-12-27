# Security and Safeguards

## Implemented layers

- Maximum input length enforced before session persistence or retrieval.
- Sensitive values are detected/redacted before memory and Gemini. Detection requires contextual labels for OTP/PIN/password/account/card credentials; normal financial amounts are preserved.
- Prompt-injection intent checks reject explicit attempts to override instructions, extract secrets/prompts, or access another session. Legitimate wording about passwords is not blocked solely because it contains `password`.
- Retrieved document text and conversation history are labelled untrusted in the Gemini prompt. Only newly retrieved policy evidence may support financial claims.
- Citation IDs, metadata and financial claims continue through existing validators. Validation does not guarantee correctness.
- Account-specific state/action requests and personalized investment recommendations receive a safe scope response; the assistant says it only has supplied static policies.

## Test results

`backend/evaluation/security_test_results.json`: mocked/offline tests using synthetic values cover redaction (including an unlabelled Luhn-valid synthetic card), amount preservation, prompt/system-secret extraction intent, cross-session access intent, legitimate password question, and account-balance scope refusal. Conversation unit suite additionally covers redacted credential non-storage and input-length enforcement.

One actual two-turn Gemini foreclosure conversation completed; no sensitive user data was used. The system does not claim complete injection prevention or compliance-grade DLP.

## Remaining security limitations

Regex checks can miss paraphrases, obfuscation, multilingual attacks, and unusual identifier formats. Retrieved content can still contain adversarial text despite prompt separation. Session IDs are not a substitute for authenticated user ownership in a future API. Rate limiting/authentication/audit storage are not implemented here.
