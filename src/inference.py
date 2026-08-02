import json
import os

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, ValidationError

load_dotenv()

BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "qwen2.5-coder-3b-instruct")

client = OpenAI(base_url=BASE_URL, api_key="not-needed")

LOGIC_PATTERNS = [
    "off-by-one", "wrong-recursion-base-case", "mutable-default-argument",
    "scope-shadowing", "type-mismatch", "infinite-loop-condition",
    "wrong-join-logic", "missing-group-by", "null-handling-error",
    "other",
]

SYSTEM_PROMPT_TEMPLATE = """You are a diagnostic engine for a coding tutor. You NEVER provide corrected code.
Analyze the given {language} code and its execution output. Respond ONLY with valid JSON, no markdown, no explanation outside JSON.

JSON schema:
{{
  "mistake": "one line description of what went wrong",
  "root_cause": "why the logic broke, explained clearly",
  "logic_pattern": "one of: """ + ", ".join(LOGIC_PATTERNS) + """",
  "hint": "a Socratic question that nudges the user toward the fix, never states the fix"
}}
"""


class DiagnosisResult(BaseModel):
    mistake: str
    root_cause: str
    logic_pattern: str
    hint: str


REVIEW_SYSTEM_PROMPT_TEMPLATE = """You are reviewing {language} code written by a learner. The code may be for a \
machine learning task, a general Python project, or a coding/DSA problem. Execution output is provided when the \
code was run, to help you debug actual errors, not just assess style.

Review it for:
1. Actual bugs or errors (if it doesn't run correctly)
2. Logical mistakes even if it runs fine (wrong approach, wrong assumptions, inefficient logic, ML-specific issues \
like data leakage or wrong evaluation, DSA-specific issues like wrong complexity or missed edge cases)

If the code is correct and sound, say so clearly in "status" and return an empty "issues" list — do not invent issues.

You must NOT include corrected code anywhere in your response. Explain and guide, don't hand over the fix.

Respond ONLY with valid JSON, no markdown, no explanation outside JSON.

JSON schema:
{{
  "status": "correct" or "has_issues",
  "issues": [
    {{
      "problem": "specific description of what is wrong",
      "explanation": "why this matters in practice - what breaks or goes wrong because of it",
      "suggestion": "how to think about fixing it, without giving the full corrected code"
    }}
  ]
}}
"""

REVEAL_FIX_SYSTEM_PROMPT_TEMPLATE = """You are a coding tutor. The learner has already seen an explanation of the \
issues in their {language} code and now wants to see the fix. Given the original code and the issues already \
identified, respond ONLY with valid JSON, no markdown, no explanation outside JSON.

JSON schema:
{{
  "corrected_code": "the full corrected code",
  "changes_explanation": "a clear before/after walkthrough of what changed and why, tied to the issues listed"
}}
"""


class ReviewIssue(BaseModel):
    problem: str
    explanation: str
    suggestion: str


class ReviewResult(BaseModel):
    status: str
    issues: list[ReviewIssue]


class FixReveal(BaseModel):
    corrected_code: str
    changes_explanation: str


def _extract_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.removeprefix("json")
    return text.strip()


def _call_model(system_prompt: str, user_prompt: str) -> str:
    response = client.chat.completions.create(
        model=MODEL_NAME,
        temperature=0.2,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    return response.choices[0].message.content


def _call_and_parse(system_prompt: str, user_prompt: str, model_cls):
    raw = _call_model(system_prompt, user_prompt)
    try:
        cleaned = _extract_json(raw)
        data = json.loads(cleaned)
        return model_cls(**data)
    except (json.JSONDecodeError, ValidationError):
        raw = _call_model(system_prompt, user_prompt)
        cleaned = _extract_json(raw)
        data = json.loads(cleaned)
        return model_cls(**data)


def diagnose(code: str, stdout: str, stderr: str, language: str, expected: str = "") -> DiagnosisResult:
    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(language=language)

    user_prompt = f"""CODE:
{code}

STDOUT:
{stdout or "(empty)"}

STDERR:
{stderr or "(empty)"}

EXPECTED OUTPUT (if provided):
{expected or "(not provided)"}
"""

    return _call_and_parse(system_prompt, user_prompt, DiagnosisResult)


def review_code(code: str, language: str, stdout: str = "", stderr: str = "") -> ReviewResult:
    system_prompt = REVIEW_SYSTEM_PROMPT_TEMPLATE.format(language=language)

    user_prompt = f"""CODE:
{code}

STDOUT:
{stdout or "(not run, or empty)"}

STDERR:
{stderr or "(not run, or empty)"}
"""

    return _call_and_parse(system_prompt, user_prompt, ReviewResult)


def reveal_fix(code: str, language: str, issues: list[ReviewIssue]) -> FixReveal:
    system_prompt = REVEAL_FIX_SYSTEM_PROMPT_TEMPLATE.format(language=language)

    issues_text = "\n".join(
        f"- {i.problem}: {i.explanation}" for i in issues
    ) or "(none - code was already correct)"

    user_prompt = f"""ORIGINAL CODE:
{code}

ISSUES ALREADY IDENTIFIED:
{issues_text}
"""

    return _call_and_parse(system_prompt, user_prompt, FixReveal)