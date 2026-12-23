"""Jev 1.14 (TypeSafe System One API) client and payloads for category_classification."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, Optional
import unicodedata

from typesafe_sdk import TypeSafeClient, RetryPolicy, TypeSafeAPIError, TypeSafeAPIConnectionError
import httpx2

from .metrics import jev_metrics
from ..core.catalog import CATEGORY_CRITERIA
from ..core.few_shots import CATEGORY_FEW_SHOTS
from ..core.prompts_loader import load_category_classification_prompt

ROOT = Path(__file__).resolve().parents[3]
ENDPOINT = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.14.0"


def normalize_query(query: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", query).casefold()))


def load_typesafe_key() -> str:
    if os.environ.get("TYPESAFE_API_KEY"):
        return os.environ["TYPESAFE_API_KEY"].strip()
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("TYPESAFE_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("Missing TYPESAFE_API_KEY in environment or .env")


def category_payload(query: str) -> Dict[str, Any]:
    step1_cfg = load_category_classification_prompt()
    criteria = dict(CATEGORY_CRITERIA)
    criteria["outside"] = step1_cfg["outside_description"]
    return {
        "model": MODEL,
        "state": {
            "CURRENT_QUERY": query,
            "EXAMPLES_NOT_CURRENT_QUERY": CATEGORY_FEW_SHOTS,
        },
        "questions": {
            "category": {
                "type": "choice",
                "instructions": step1_cfg["instructions"],
                "criteria": criteria,
            }
        },
    }


@dataclass
class JevCallResult:
    answers: Dict[str, Any]
    latency_seconds: float
    cost_usd: float
    usage: Dict[str, Any]
    metrics: dict | None = None


class JevClient:
    """Thread-safe TypeSafe Jev 1.14 client with connection pooling and budget tracking."""

    def __init__(self, api_key: Optional[str] = None, budget_usd: float = 0.50, timeout: float = 30.0):
        self.api_key = api_key or load_typesafe_key()
        self.budget_usd = budget_usd
        self.total_cost_usd = 0.0
        self.timeout = timeout
        self.session = TypeSafeClient(
            api_key=self.api_key,
            base_url="https://api.typesafe.ai",
            model=MODEL,
            compression="zstd",
            timeout=httpx2.Timeout(self.timeout, connect=10.0),
            retry=RetryPolicy(max_retries=2),
        )
        self.lock = threading.Lock()

    def call(self, payload: Dict[str, Any]) -> JevCallResult:
        with self.lock:
            if self.total_cost_usd >= self.budget_usd:
                raise RuntimeError(f"Jev budget exceeded: ${self.total_cost_usd:.6f} >= ${self.budget_usd:.6f}")
            t0 = time.perf_counter()
            try:
                response = self.session.system_one(
                    state=payload["state"], questions=payload["questions"], model=MODEL,
                )
            except TypeSafeAPIError as error:
                safe_text = str(error).replace(self.api_key, "[REDACTED]")
                raise RuntimeError(f"Jev HTTP {error.status}: {safe_text[:400]}") from None
            except TypeSafeAPIConnectionError:
                raise RuntimeError("Jev network error") from None
            data = response.model_dump()

            answers = data.get("answers", {})
            if set(answers.keys()) != set(payload["questions"].keys()):
                raise ValueError("Jev response question IDs do not match requested question IDs")
            for qid, qspec in payload["questions"].items():
                if not isinstance(answers[qid], dict) or answers[qid].get("choice") not in qspec["criteria"]:
                    raise ValueError(f"Jev returned invalid choice for {qid}: {answers.get(qid)!r}")

            usage = data.get("usage", {})
            tokens = usage.get("input_tokens")
            if not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0:
                raise ValueError("Jev response is missing valid input_tokens")
            cost = tokens * (0.042 / 1_000_000)
            self.total_cost_usd += float(cost)
            elapsed = time.perf_counter() - t0
            return JevCallResult(
                answers=answers,
                latency_seconds=elapsed,
                metrics=jev_metrics(usage, elapsed, cost),
                cost_usd=float(cost),
                usage=usage,
            )

    def warmup(self) -> float:
        """Send a minimal 1-question warmup call to establish the TLS session."""
        payload = {
            "model": MODEL,
            "state": {"CURRENT_QUERY": "black t-shirt"},
            "questions": {
                "warmup": {
                    "type": "choice",
                    "instructions": "Select T-shirts.",
                    "criteria": {"T-shirts": "A T-shirt.", "outside": "Other."},
                }
            },
        }
        res = self.call(payload)
        return res.latency_seconds
