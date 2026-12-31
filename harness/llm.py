"""Minimal OpenAI and Anthropic chat clients with tool use. Standard library only.

Keys come from the environment: OPENAI_API_KEY or ANTHROPIC_API_KEY. The model name is
always passed in by the caller, so nothing here goes stale when model names change.
Each adapter keeps its own message list and exposes the same three methods:
start(system, user), step(), add_tool_results(results).
A step returns {"text": str, "tool_calls": [{"id", "name", "args"}]}.
"""
import json
import os
import urllib.error
import urllib.request


def default_post(url: str, headers: dict, body: dict, timeout: int = 180) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=dict(headers, **{"content-type": "application/json"}))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raise RuntimeError("HTTP %d from %s: %s" % (err.code, url, err.read().decode("utf-8", "replace")[:500]))


def need_key(name: str) -> str:
    key = os.environ.get(name, "").strip()
    if not key:
        raise SystemExit("%s is not set. Set it in your environment (never put keys in files)." % name)
    return key


class OpenAIAdapter:
    URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, model, tools, api_key=None, post=default_post):
        self.model, self.post = model, post
        self.key = api_key or need_key("OPENAI_API_KEY")
        self.tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                        "parameters": t["parameters"]}} for t in tools]
        self.messages = []
        self.usage = {"input_tokens": 0, "output_tokens": 0}

    def start(self, system, user):
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def step(self):
        body = {"model": self.model, "messages": self.messages, "tools": self.tools}
        resp = self.post(self.URL, {"authorization": "Bearer " + self.key}, body)
        u = resp.get("usage") or {}
        self.usage["input_tokens"] += u.get("prompt_tokens", 0)
        self.usage["output_tokens"] += u.get("completion_tokens", 0)
        msg = resp["choices"][0]["message"]
        self.messages.append(msg)
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except ValueError:
                args = {}
            calls.append({"id": c["id"], "name": c["function"]["name"], "args": args})
        return {"text": msg.get("content") or "", "tool_calls": calls}

    def add_tool_results(self, results):
        for r in results:
            self.messages.append({"role": "tool", "tool_call_id": r["id"], "content": r["output"]})


class AnthropicAdapter:
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, model, tools, api_key=None, post=default_post, max_tokens=4096):
        self.model, self.post, self.max_tokens = model, post, max_tokens
        self.key = api_key or need_key("ANTHROPIC_API_KEY")
        self.tools = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
        self.system, self.messages = "", []
        self.usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}

    def start(self, system, user):
        self.system = system
        self.messages = [{"role": "user", "content": user}]

    def step(self):
        body = {"model": self.model, "max_tokens": self.max_tokens, "system": self.system,
                "messages": self.messages, "tools": self.tools}
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        resp = self.post(self.URL, headers, body)
        u = resp.get("usage") or {}
        for k in self.usage:
            self.usage[k] += u.get(k, 0)
        self.messages.append({"role": "assistant", "content": resp["content"]})
        text = "".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text")
        calls = [{"id": b["id"], "name": b["name"], "args": b.get("input") or {}}
                 for b in resp["content"] if b.get("type") == "tool_use"]
        return {"text": text, "tool_calls": calls}

    def add_tool_results(self, results):
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": r["id"], "content": r["output"]} for r in results]})


def make_adapter(provider, model, tools, **kw):
    if provider == "openai":
        return OpenAIAdapter(model, tools, **kw)
    if provider == "anthropic":
        return AnthropicAdapter(model, tools, **kw)
    raise ValueError("provider must be 'openai' or 'anthropic'")
