"""Shared Claude API client wrapper for all agents."""
import asyncio
import json
import logging
import random
import re

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Process-wide cap on concurrent Claude calls. The engine fan-out (13 recommenders +
# learners) can trip rate limits when run in parallel. Lower if you still see 429s.
_MAX_CONCURRENT = max(1, int(getattr(settings, "LLM_MAX_CONCURRENCY", 4)))
_SEMAPHORE = asyncio.Semaphore(_MAX_CONCURRENT)

# Optional min interval between successful calls (seconds, per-process). 0 disables.
_MIN_INTERVAL_S = float(getattr(settings, "LLM_MIN_INTERVAL_S", 0.0))
_LAST_CALL_TS: float = 0.0
_PACE_LOCK = asyncio.Lock()


async def _pace():
    """Enforce a minimum gap between outbound calls (per-process), if configured."""
    if _MIN_INTERVAL_S <= 0:
        return
    global _LAST_CALL_TS
    async with _PACE_LOCK:
        loop = asyncio.get_event_loop()
        now = loop.time()
        wait = _MIN_INTERVAL_S - (now - _LAST_CALL_TS)
        if wait > 0:
            await asyncio.sleep(wait)
        _LAST_CALL_TS = asyncio.get_event_loop().time()


class ClaudeClient:
    """Wrapper around Anthropic API for all agent calls."""

    def __init__(self):
        self.api_key = settings.ANTHROPIC_API_KEY
        self.base_url = "https://api.anthropic.com/v1/messages"
        self.model = settings.ANTHROPIC_MODEL

    async def complete(
        self,
        system: str,
        messages: list,
        tools: list | None = None,
        max_tokens: int = 4096,
        timeout: float = 120.0,
        retries: int = 5,
    ) -> dict:
        """Make a Claude API call with proper error handling and retries."""
        if not self.api_key:
            raise Exception("ANTHROPIC_API_KEY not configured")

        headers = {
            "x-api-key": self.api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
        }

        payload: dict = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools

        async with _SEMAPHORE:
            for attempt in range(retries):
                await _pace()
                try:
                    async with httpx.AsyncClient() as client:
                        response = await client.post(
                            self.base_url, headers=headers, json=payload, timeout=timeout,
                        )

                    if response.status_code == 200:
                        return response.json()

                    if response.status_code == 429:
                        retry_after = response.headers.get("retry-after")
                        if retry_after and retry_after.isdigit():
                            wait = int(retry_after) + random.uniform(0.5, 2.0)
                        else:
                            wait = min(60, 2 ** attempt) + random.uniform(0.5, 2.0)
                        logger.warning(
                            f"Rate limited, retrying in {wait:.1f}s (attempt {attempt + 1}/{retries})"
                        )
                        await asyncio.sleep(wait)
                        continue

                    if response.status_code == 529:
                        wait = 5 * (attempt + 1) + random.uniform(0, 1.5)
                        logger.warning(f"API overloaded, retrying in {wait:.1f}s...")
                        await asyncio.sleep(wait)
                        continue

                    if response.status_code in (500, 502, 503, 504):
                        wait = 5 * (attempt + 1) + random.uniform(0, 1.5)
                        logger.warning(f"Claude server {response.status_code}, retrying in {wait:.1f}s")
                        await asyncio.sleep(wait)
                        continue

                    logger.error(f"Claude API error {response.status_code}: {response.text[:600]}")
                    if attempt < retries - 1:
                        await asyncio.sleep(2 ** attempt + random.uniform(0, 1))
                        continue
                    raise Exception(f"Claude API error: {response.status_code}")

                except httpx.TimeoutException:
                    logger.warning(f"Request timeout, attempt {attempt + 1}/{retries}")
                    if attempt < retries - 1:
                        await asyncio.sleep(2 ** attempt + random.uniform(0, 1))
                        continue
                    raise

        raise Exception("Max retries exceeded for Claude API call")

    async def complete_with_search(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 4096,
    ) -> str:
        """Convenience method for calls that need web search.

        The web_search tool is a server-side tool — Anthropic handles search
        execution. We just send the request and extract text from the response.
        """
        tools = [{"type": "web_search_20250305", "name": "web_search"}]

        data = await self.complete(
            system=system,
            messages=[{"role": "user", "content": user_message}],
            tools=tools,
            max_tokens=max_tokens,
            timeout=120.0,
        )

        text_parts = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_parts.append(block["text"])
        return "\n".join(text_parts)

    async def complete_text(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 4096,
    ) -> str:
        """Simple text completion without tools."""
        data = await self.complete(
            system=system,
            messages=[{"role": "user", "content": user_message}],
            max_tokens=max_tokens,
            timeout=60.0,
        )

        text_parts = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_parts.append(block["text"])
        return "\n".join(text_parts)

    @staticmethod
    def extract_json(text: str):
        """Best-effort JSON extractor from Claude's response text."""
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except json.JSONDecodeError:
                pass
        for start_char, end_char in [("{", "}"), ("[", "]")]:
            start = text.find(start_char)
            if start != -1:
                depth = 0
                for i in range(start, len(text)):
                    if text[i] == start_char:
                        depth += 1
                    elif text[i] == end_char:
                        depth -= 1
                        if depth == 0:
                            try:
                                return json.loads(text[start:i + 1])
                            except json.JSONDecodeError:
                                break
        raise ValueError(f"Could not extract JSON from response: {text[:200]}")
