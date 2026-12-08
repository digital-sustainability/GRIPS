"""
Step 3 of both lanes — LLM verifies that the statement is explicitly present in context.
"""

from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

from config import CHECKER_MODEL, LLM_CHECKER_MAX_CHARS
from shared.llm_client import complete_async
from shared.logging_config import get_logger
from shared.tracing import traced
from shared.exceptions import LLMParsingError, VerificationError
from shared.run_config import resolve

logger = get_logger("llm-checker")


_SYSTEM_PROMPT = """\
Du bist ein strikter Faktenprüfer. Deine Aufgabe ist es zu bestimmen, ob eine gegebene Aussage
EXPLIZIT durch den bereitgestellten Quelltext gestützt wird — nicht nur thematisch verwandt ist.

Regeln:
- Gib nur true zurück, wenn die genaue Behauptung in der Aussage auf spezifische
  Sätze im Quelltext zurückgeführt werden kann.
- Paraphrasierungen zählen, aber die zugrunde liegende Tatsache muss vorhanden sein.
- Schlussfolgere oder extrapoliere nicht.

Antworte nur mit gültigem JSON:
{"supported": true|false, "confidence": 0.0-1.0, "reason": "Erklärung in einem Satz"}
"""


@traced(
    "checker.llm_judge",
    kind="LLM",
    tracer="checker",
    input=lambda ba: ba["statement"][:400],
    output=lambda r: f"supported={r[0]} conf={r[1]:.2f}",
)
async def llm_check_statement(
    statement: str,
    context_text: str,
    *,
    __span__=None,
) -> tuple[bool, float, str]:
    """
    Ask the configured LLM if 'statement' is explicitly supported by 'context_text'.

    Returns:
        (supported: bool, confidence: float, reason: str)

    Raises:
        LLMParsingError: If LLM response cannot be parsed
        VerificationError: If LLM invocation fails
    """
    max_context_chars = resolve("llm_checker_max_chars", LLM_CHECKER_MAX_CHARS)
    model = resolve("checker_model", CHECKER_MODEL)

    from openinference.semconv.trace import SpanAttributes

    __span__.set_attribute(SpanAttributes.LLM_MODEL_NAME, model)

    truncated: str = context_text[:max_context_chars]
    user_message: str = f"Statement: {statement}\n\nSource text:\n{truncated}"
    raw: str = ""

    try:
        raw = await complete_async(
            model,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )
        logger.debug("LLM raw response type=%s raw=%r", type(raw).__name__, raw)
        if raw is None:
            logger.error("LLM returned None response")
            raise VerificationError("LLM returned None response")
        if not isinstance(raw, str):
            logger.error("LLM returned non-string response: type=%s raw=%r", type(raw).__name__, raw)
            raise VerificationError("LLM returned non-string response")

        #strip ```json and ``` if present
        raw = raw.replace('```json', '').replace('```', '').strip()

        __span__.set_attribute("llm.raw_chars", len(raw))
        result: dict = json.loads(raw)
        return (
            bool(result["supported"]),
            float(result.get("confidence", 0.0)),
            result.get("reason", "")
        )
    except json.JSONDecodeError as e:
        logger.warning(
            "LLM response parse failed at position %d: %s; raw=%s",
            e.pos,
            e.msg,
            raw,
        )
        raise LLMParsingError(f"LLM response is not valid JSON: {e.msg}") from e
    except KeyError as e:
        logger.warning(
            "LLM response missing required field: %s; raw=%s",
            e,
            raw,
        )
        raise LLMParsingError(f"LLM response schema invalid: {e}") from e
    except (LLMParsingError, VerificationError):
        raise
    except Exception as e:
        logger.error(
            "LLM checker failed: %s: %s; raw=%s",
            type(e).__name__,
            e,
            raw,
        )
        raise VerificationError(f"Verification failed: {e}") from e
