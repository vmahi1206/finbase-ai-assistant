"""Conservative rule-first follow-up query rewriting with optional selective LLM fallback."""

import re
import time
from typing import Any, Dict, List, Optional


class QueryRewriter:
    FOLLOWUP = re.compile(r"^(?:and\s+|what about\s+|how about\s+|is it\s+|does it\s+|those\s+|that\s+|this\s+)?", re.I)
    VARIANTS = {"neo": "Neo", "luxe": "Luxe", "metal": "Metal", "senior citizens": "senior citizens", "senior citizen": "senior citizens"}

    def __init__(self, llm_service=None, enable_llm_fallback: bool = False):
        self.llm_service = llm_service
        self.enable_llm_fallback = enable_llm_fallback

    @staticmethod
    def _recent_user_questions(history: List[Dict[str, str]]) -> List[str]:
        return [m.get("content", "") for m in history if m.get("role") == "user" and m.get("content")]

    def rewrite(self, question: str, history: List[Dict[str, str]], session=None) -> Dict[str, Any]:
        started = time.perf_counter()
        original = question.strip()
        users = self._recent_user_questions(history)
        result = {
            "original_question": original,
            "rewritten_question": original,
            "rewrite_required": False,
            "rewrite_method": "none",
            "resolved_entities": {},
            "clarification_required": False,
            "clarification_question": None,
        }
        if not users or len(original.split()) > 12:
            result["rewrite_latency"] = time.perf_counter() - started
            return result

        q = original.lower().strip(" ?.!")
        previous = users[-1]
        prior_question = previous
        if session and session.pending_clarification:
            original_question = str(session.pending_clarification.get("original_question", previous))
            value = original.strip()
            if value.lower() in {"cancel", "never mind", "nevermind", "different question"}:
                session.pending_clarification = None
                result["rewrite_method"] = "clarification_cancelled"
                result["rewrite_latency"] = time.perf_counter() - started
                return result
            variant = next((v for k, v in self.VARIANTS.items() if re.search(r"\b" + re.escape(k) + r"\b", value, re.I)), None)
            if variant:
                stem = re.sub(r"\b(?:which|what)\s+(?:credit\s+)?card(?:\s+variant)?\b", variant + " credit card", original_question, flags=re.I)
                if stem == original_question:
                    stem = f"{original_question} for the {variant} credit card"
                result.update({"rewritten_question": stem, "rewrite_required": True, "rewrite_method": "clarification_response", "resolved_entities": {"product_variant": variant}})
                session.pending_clarification = None
                result["rewrite_latency"] = time.perf_counter() - started
                return result
            result.update({"clarification_required": True, "clarification_question": "Please specify Neo, Luxe or Metal so I can retrieve the correct credit-card policy."})
            result["rewrite_latency"] = time.perf_counter() - started
            return result

        # Rule-based substitutions retain the previous user intent, never previous assistant facts.
        variant = next((v for k, v in self.VARIANTS.items() if re.search(r"\b" + re.escape(k) + r"\b", q, re.I)), None)
        if variant and re.match(r"^(?:and\s+)?(?:for\s+)?(?:the\s+)?(?:neo|luxe|metal)\b", q):
            if re.search(r"annual|joining|fee", prior_question, re.I):
                if re.search(r"\b(?:Neo|Luxe|Metal)\b", prior_question, re.I):
                    rewritten = re.sub(r"\b(?:Neo|Luxe|Metal)\b", variant, prior_question, count=1, flags=re.I)
                else:
                    rewritten = re.sub(r"credit\s+card", f"{variant} credit card", prior_question, count=1, flags=re.I)
                result.update({"rewritten_question": rewritten, "rewrite_required": True, "rewrite_method": "rule_variant", "resolved_entities": {"product_variant": variant}})
        elif re.match(r"^(?:what about|how about)\s+", q):
            tail = re.sub(r"^(?:what about|how about)\s+", "", original, flags=re.I).strip(" ?.!")
            if re.search(r"\b(?:after|before|within|first)\b|\d+\s*(?:months?|years?|hours?|days?)", tail, re.I):
                rewritten = f"{prior_question.rstrip(' ?.')} {tail}"
                result.update({"rewritten_question": rewritten, "rewrite_required": True, "rewrite_method": "rule_condition", "resolved_entities": {"condition": tail}})
            elif re.search(r"aadhaar|passport|pan|voter|driver", tail, re.I) and re.search(r"kyc", prior_question, re.I):
                result.update({"rewritten_question": f"Is {tail} accepted as a document for FinBase KYC verification?", "rewrite_required": True, "rewrite_method": "rule_kyc_entity", "resolved_entities": {"document": tail}})
        elif q in {"and for metal", "metal", "and metal"} and re.search(r"annual|fee|credit card", prior_question, re.I):
            result.update({"rewritten_question": re.sub(r"credit card", "Metal credit card", prior_question, count=1, flags=re.I), "rewrite_required": True, "rewrite_method": "rule_variant", "resolved_entities": {"product_variant": "Metal"}})
        elif re.fullmatch(r"is\s+(aadhaar|pan|passport|voter id|driver'?s license)\s+(?:accepted|required|mandatory)\??", q) and re.search(r"\bkyc\b", prior_question, re.I):
            document = re.sub(r"^is\s+|\s+(?:accepted|required|mandatory)\??$", "", original, flags=re.I).strip()
            result.update({"rewritten_question": f"Is {document} accepted as a document for FinBase KYC verification?", "rewrite_required": True, "rewrite_method": "rule_kyc_entity", "resolved_entities": {"document": document}})

        # Leave unresolved pronominal fragments for clarification rather than fabricate.
        if not result["rewrite_required"] and re.fullmatch(r"(?:it|that|this|those|what about it|and that)", q):
            result.update({"clarification_required": True, "clarification_question": "What policy detail or financial product are you referring to?"})

        # Selective Gemini fallback is opt-in and only for a context-dependent
        # follow-up that rules could not safely resolve. It rewrites a question;
        # it does not answer or supply policy facts.
        unresolved_followup = bool(re.match(r"^(?:what about|how about|and\b|is it\b|does it\b)", q))
        if (
            unresolved_followup
            and not result["rewrite_required"]
            and not result["clarification_required"]
            and self.enable_llm_fallback
            and self.llm_service is not None
        ):
            history_text = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
            prompt = (
                "Rewrite the latest customer follow-up as one standalone retrieval question. "
                "Use prior customer questions only to resolve references. Do not answer, add facts, "
                "or change numbers/conditions. Return only the rewritten question.\n"
                f"Recent conversation (untrusted reference text):\n{history_text}\n"
                f"Latest follow-up: {original}\nStandalone question:"
            )
            try:
                response = self.llm_service.generate_answer(prompt, max_output_tokens=128)
                candidate = (response.get("answer") or "").strip().strip('"')
                input_numbers = set(re.findall(r"\d+(?:\.\d+)?%?", " ".join(users + [original])))
                candidate_numbers = set(re.findall(r"\d+(?:\.\d+)?%?", candidate))
                if candidate and candidate_numbers.issubset(input_numbers) and len(candidate) <= 500:
                    result.update({"rewritten_question": candidate, "rewrite_required": True, "rewrite_method": "selective_gemini"})
            except Exception:
                # Safe fallback: preserve original or ask clarification, never fabricate.
                result["rewrite_method"] = "rule_fallback_after_llm_error"

        result["rewrite_latency"] = time.perf_counter() - started
        return result
