
"""Uses Groq's vision model to read diagrams and generate code."""

import base64
import json
import os
import re

from groq import Groq

from .demo import demo_result
from .prompts import build_prompt

DEFAULT_MODEL = "qwen/qwen3.8-27b"


class LLMError(Exception):
    """A problem the user can act on."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def extract_json(text: str) -> dict:
    """Extract JSON from the model response."""
    text = text.strip()

    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()

    start, end = text.find("{"), text.rfind("}")

    if start == -1 or end <= start:
        raise ValueError("No JSON object in reply")

    data = json.loads(text[start:end + 1])

    if not isinstance(data, dict):
        raise ValueError("Reply JSON is not an object")

    return data


def _strip_code_fence(code: str) -> str:
    code = code.strip("\n")
    match = re.match(
        r"^```[a-zA-Z+]*\n(.*?)\n?```\s*$",
        code,
        re.S
    )
    return match.group(1) if match else code


def normalize(data: dict, language: str) -> dict:
    """Convert model response into the frontend's expected format."""

    trace = []

    for i, raw in enumerate(data.get("trace") or [], start=1):
        if not isinstance(raw, dict):
            continue

        trace.append({
            "step": i,
            "element": str(raw.get("element", "")),
            "explanation": str(raw.get("explanation", "")),
            "state": str(raw.get("state", "")),
        })

    return {
        "diagram_type": str(data.get("diagram_type") or "other"),
        "title": str(data.get("title") or "Untitled sketch"),
        "summary": str(data.get("summary") or ""),
        "language": language,
        "code": _strip_code_fence(str(data.get("code") or "")),
        "sample_stdin": str(data.get("sample_stdin") or ""),
        "trace": trace,
        "uncertainties": [
            str(u) for u in (data.get("uncertainties") or []) if u
        ],
    }


def analyze_sketch(
    image_bytes: bytes,
    mime_type: str,
    language: str
) -> dict:

    if os.getenv("DEMO_MODE") == "1":
        return demo_result(language)

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise LLMError(
            "GROQ_API_KEY is missing. Add it to your .env file.",
            status=503,
        )

    try:
        client = Groq(api_key=api_key)

        # Convert uploaded image into base64.
        encoded_image = base64.b64encode(
            image_bytes
        ).decode("utf-8")

        image_url = (
            f"data:{mime_type};base64,{encoded_image}"
        )

        prompt = build_prompt(language)
        model = os.getenv("GROQ_MODEL", DEFAULT_MODEL)

        for attempt in range(2):

            response = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": prompt,
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": image_url
                                },
                            },
                        ],
                    }
                ],
                temperature=0.2,
                max_completion_tokens=6000,
                response_format={"type": "json_object"},
            )

            result_text = (
                response.choices[0].message.content or ""
            )

            try:
                return normalize(
                    extract_json(result_text),
                    language
                )

            except (ValueError, json.JSONDecodeError):
                prompt += (
                    "\n\nYour previous reply was invalid. "
                    "Return only the required JSON object."
                )

        raise LLMError(
            "The model did not return valid JSON. Please try again."
        )

    except LLMError:
        raise

    except Exception as exc:
        raise LLMError(
            f"Groq model call failed: {exc}"
        ) from exc
