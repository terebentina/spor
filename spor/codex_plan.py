"""Steps planned with the user's ChatGPT plan, through the Codex CLI they installed and signed in to themselves.

`codex app-server` speaks JSON-RPC, one object per line. Spor never reads or copies the sign-in: Codex uses it by itself.
What is on the screen may try to give the model orders, so Codex may only answer with text here: its shell, browser, plugins and
web search are switched off, every MCP server of the user's own settings too, and a turn that starts any tool is broken off.
"""
from __future__ import annotations

import atexit
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

from .wire import still_wanted

NAME = "ChatGPT (your plan, through Codex)"
SUGGEST = ["gpt-6.1-terra", "gpt-6-luna", "gpt-6.3-astra"]      # the first two took 1.5 s for a small step, the third 2.5 to 3 s (23 December 2026)
UNWANTED = ("shell_tool", "unified_exec", "apps", "plugins", "browser_use", "browser_use_external", "computer_use", "in_app_browser", "in_app_voice",
            "image_generation", "view_image", "multi_agent", "multi_agent_v2", "memories", "hooks", "goals", "tool_suggest",
            "web_search_request", "web_search_cached", "standalone_web_search")
ONLY_WORDS = {"userMessage", "agentMessage", "reasoning", "plan", "contextCompaction"}


class CodexError(RuntimeError):
    pass


def _run(codex: str, *args: str) -> str:
    try:
        r = subprocess.run([codex, *args], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL, env=_env())
    except (OSError, subprocess.SubprocessError) as e:
        raise CodexError(f"Codex did not run ({type(e).__name__})") from None
    if r.returncode:
        raise CodexError(f"`codex {args[0]}` failed")
    return r.stdout


def _env() -> dict[str, str]:
    """Without API keys: Codex would use one of those instead of the plan."""
    return {k: v for k, v in os.environ.items() if not re.search(r"_(API_KEY|TOKEN|SECRET)$", k)}


def command() -> tuple[list[str], set[str]]:
    """The locked command line, and the names of the MCP servers that it switches off."""
    codex = shutil.which("codex")
    if not codex:
        raise CodexError("the Codex CLI is not installed")
    known = {line.split()[0] for line in _run(codex, "features", "list").splitlines() if line.strip()}
    if "shell_tool" not in known:
        raise CodexError("this version of Codex cannot switch its shell off, so Spor does not use it")
    off = [x for f in UNWANTED if f in known for x in ("--disable", f)]
    servers = {s["name"] for s in json.loads(_run(codex, *off, "mcp", "list", "--json"))}
    if odd := [s for s in servers if not re.fullmatch(r"[\w-]+", s)]:
        raise CodexError(f"the MCP server {odd[0]!r} in Codex's settings cannot be switched off because of its name")
    return [codex, "app-server", *off, "-c", 'web_search="disabled"',
            *(x for s in sorted(servers) for x in ("-c", f"mcp_servers.{s}.enabled=false"))], servers


class Codex:
    """One running app-server. Several questions may be under way at the same time; each is a thread of its own that is not saved."""

    def __init__(self):
        argv, servers = command()
        self._folder = tempfile.mkdtemp(prefix="spor-codex-")
        self._proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd=self._folder, env=_env())
        self._lock, self._last = threading.Lock(), 0
        self._answers: dict[int, queue.Queue] = {}
        self._turns: dict[str, queue.Queue] = {}
        threading.Thread(target=self._read, daemon=True, name="spor-codex").start()
        try:
            self.request("initialize", {"clientInfo": {"name": "spor", "title": "Spor", "version": "1"}, "capabilities": {}})
            self._send({"method": "initialized"})
            if ((self.request("account/read", {}).get("account")) or {}).get("type") != "chatgpt":
                raise CodexError("Codex is not signed in with ChatGPT. Run: codex login")
            for s in self.request("mcpServerStatus/list", {}).get("data", []):
                if s.get("name") not in servers or s.get("tools"):
                    raise CodexError(f"the MCP server {s.get('name')!r} of Codex is still on, so Spor does not use it")
        except BaseException:
            self.close()
            raise

    @property
    def alive(self) -> bool:
        return self._proc.poll() is None

    def close(self):
        if self.alive:
            self._proc.terminate()
        shutil.rmtree(self._folder, ignore_errors=True)

    def _send(self, message: dict):
        try:
            with self._lock:
                self._proc.stdin.write(json.dumps(message) + "\n")
                self._proc.stdin.flush()
        except (OSError, ValueError):
            raise CodexError("Codex has stopped") from None

    def _read(self):
        for line in self._proc.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if "method" not in m:
                if (q := self._answers.pop(m.get("id"), None)) is not None:
                    q.put(m)
                continue
            if "id" in m:              # Codex asks for a permission or a tool: never
                try:
                    self._send({"id": m["id"], "error": {"code": -32601, "message": "not allowed"}})
                except CodexError:
                    break
            if (q := self._turns.get((m.get("params") or {}).get("threadId"))) is not None:
                q.put(m)
        for q in [*self._answers.values(), *self._turns.values()]:
            q.put(None)

    def request(self, method: str, params: dict, timeout: float = 30) -> dict:
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._last += 1
            n = self._last
        self._answers[n] = q
        self._send({"method": method, "id": n, "params": params})
        try:
            m = q.get(timeout=timeout)
        except queue.Empty:
            self._answers.pop(n, None)
            raise CodexError(f"Codex did not answer in {timeout:.0f} s") from None
        if m is None:
            raise CodexError("Codex has stopped")
        if "error" in m:
            raise CodexError(str(m["error"].get("message"))[:300])
        return m.get("result") or {}

    def models(self) -> list[str]:
        return [m["model"] for m in self.request("model/list", {}).get("data", [])]

    def ask(self, rules: str, said: list[dict], model: str, effort: str, timeout: float) -> tuple[str, dict]:
        """(the answer, the tokens it took). said: text and image items of the app-server's protocol."""
        thread = self.request("thread/start", {"model": model, "ephemeral": True, "sandbox": "read-only", "approvalPolicy": "never",
                                               "cwd": self._folder, "baseInstructions": rules})["thread"]["id"]
        q = self._turns[thread] = queue.Queue()
        turn, text, use, end = None, "", {}, time.monotonic() + timeout
        try:
            turn = self.request("turn/start", {"threadId": thread, "input": said, "effort": effort})["turn"]["id"]
            while True:
                still_wanted()
                if time.monotonic() > end:
                    raise CodexError(f"no answer in {timeout:.0f} s")
                try:
                    m = q.get(timeout=0.2)
                except queue.Empty:
                    continue
                if m is None:
                    raise CodexError("Codex has stopped")
                p, item = m.get("params") or {}, (m.get("params") or {}).get("item") or {}
                if "id" in m or item and item.get("type") not in ONLY_WORDS:
                    raise CodexError("Codex wanted to use a tool of its own, so the step was broken off")
                if m["method"] == "item/completed" and item.get("type") == "agentMessage":
                    text = item.get("text") or text
                elif m["method"] == "thread/tokenUsage/updated":
                    use = (p.get("tokenUsage") or {}).get("last") or {}
                elif m["method"] == "turn/completed":
                    turn = None
                    if (p["turn"].get("status")) != "completed":
                        raise CodexError(str((p["turn"].get("error") or {}).get("message") or "the turn failed")[:300])
                    return text, use
        finally:
            self._turns.pop(thread, None)
            if turn and self.alive:
                try:
                    self._send({"method": "turn/interrupt", "id": -1, "params": {"threadId": thread, "turnId": turn}})
                except CodexError:
                    pass


_running: Codex | None = None
_starting = threading.Lock()


def shared() -> Codex:
    global _running
    with _starting:
        if _running is None or not _running.alive:
            _running = Codex()
        return _running


@atexit.register
def stop():
    if _running is not None:
        _running.close()
