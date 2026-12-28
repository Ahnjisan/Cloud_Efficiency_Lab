"""Claude Haiku 5.5 behind the small interface the PoC expects from langchain: llm.invoke(prompt).content.

The API key is read from the Windows user environment into memory. It is never printed, logged or written to a file.
Every raw response is appended to a JSONL file, and a shared ledger stops new calls before the total passes the cap.
"""
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import threading
import time

MODEL = "claude-haiku-5-5"
CAP_USD, RESERVE_USD = 3.0, 0.05          # stop while this much is still left for calls already in flight
# USD per million tokens, prompts up to 100,000 tokens, https://platform.claude.com/docs/en/about-claude/pricing (2026-12-28)
PRICE = {"input_tokens": 0.10, "cache_creation_input_tokens": 0.125, "cache_read_input_tokens": 0.01, "output_tokens": 0.50}
RAW = Path(__file__).resolve().parent / "raw"
LOCK = threading.Lock()


class BudgetStop(BaseException):
    """BaseException, so that the PoC's `except Exception` cannot swallow it."""


def api_key():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "ANTHROPIC_API_KEY")[0]
        except FileNotFoundError:
            key = None
    elif not key and "microsoft" in os.uname().release.lower():      # WSL
        key = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[Environment]::GetEnvironmentVariable('ANTHROPIC_API_KEY','User')"],
                             capture_output=True, text=True).stdout.strip()
    return key or None


def cost(usage):
    return sum((usage.get(k) or 0) * p for k, p in PRICE.items()) / 1e6


def spent():
    """All stages, all processes. A last line without a newline is still being written by another process."""
    return sum(json.loads(line)["usd"] for f in RAW.glob("*.jsonl") for line in f.read_text(encoding="utf-8").split("\n")[:-1])


class Reply:
    def __init__(self, content):
        self.content = content


def unfence(text):
    """Claude has no json_object mode, so an outer ```json fence can appear. Only that fence is removed."""
    fence = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, re.S)
    return Reply(fence[1] if fence else text)


class Haiku:
    """temperature is not sent: this model only accepts its default, 1, which is also what the PoC uses. Effort stays at the default, medium."""

    def __init__(self, stage="load", max_tokens=64000, **_ignored):
        import anthropic
        key = api_key()
        if not key:
            raise SystemExit("ANTHROPIC_API_KEY: 없음")
        self.client, self.stage, self.max_tokens = anthropic.Anthropic(api_key=key, max_retries=4), stage, max_tokens

    def invoke(self, prompt, tag=None, cache_split=None):
        import anthropic
        with LOCK:
            if spent() > CAP_USD - RESERVE_USD:
                raise BudgetStop(f"spent {spent():.3f} USD of {CAP_USD}")
        content = prompt
        if cache_split and prompt.count(cache_split) == 1:            # same text in two blocks; the first one is cached
            head, tail = prompt.split(cache_split)
            content = [{"type": "text", "text": head, "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": cache_split + tail}]
        start = time.perf_counter()
        try:
            with self.client.messages.stream(model=MODEL, max_tokens=self.max_tokens, messages=[{"role": "user", "content": content}]) as s:
                m = s.get_final_message()
        except anthropic.APIStatusError as e:
            raise RuntimeError(f"API error {e.status_code} {type(e).__name__}") from None
        except anthropic.APIConnectionError as e:
            raise RuntimeError(type(e).__name__) from None
        text = "".join(b.text for b in m.content if b.type == "text")
        usage = {k: getattr(m.usage, k, None) or 0 for k in PRICE}
        reply = unfence(text)
        row = {"stage": self.stage, "tag": tag, "model": m.model, "seconds": round(time.perf_counter() - start, 3), "stop_reason": m.stop_reason,
               "usage": usage, "usd": cost(usage), "fenced": reply.content != text, "text": text}
        with LOCK:
            RAW.mkdir(exist_ok=True)
            with (RAW / f"{self.stage}-{os.getpid()}.jsonl").open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.last = row
        return reply


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("ANTHROPIC_API_KEY:", "있음" if api_key() else "없음")
    if sys.argv[1:] == ["test"]:
        h = Haiku("test", max_tokens=2000)
        print(h.invoke('Return JSON only: {"ok": true}').content)
        print({k: v for k, v in h.last.items() if k != "text"})
