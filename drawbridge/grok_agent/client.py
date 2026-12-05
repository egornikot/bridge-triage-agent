"""xAI client via the OpenAI SDK, with model auto-pick and a local response cache."""
import hashlib, json, os, sqlite3, time
from . import config

_client = None
_models = None

def has_key() -> bool:
    return bool(os.environ.get("XAI_API_KEY"))

def client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=os.environ["XAI_API_KEY"], base_url=config.XAI_BASE_URL, timeout=25, max_retries=1)
    return _client

def list_models():
    global _models
    if _models is None:
        _models = sorted(m.id for m in client().models.list())
    return _models

def _pick(prefs):
    ids = list_models()
    for p in prefs:
        for m in ids:
            if m.startswith(p):
                return m
    return ids[0]

def text_model():
    # Fast, cheap models first: the demo must not wait on the network.
    return config.TEXT_MODEL or _pick(["grok-4-1-fast-non-reasoning", "grok-4-fast-non-reasoning",
                                        "grok-4-1-fast", "grok-4-fast", "grok-5", "grok-4", "grok-3"])

def vision_model():
    return config.VISION_MODEL or _pick(["grok-4-1-fast", "grok-4-fast", "grok-5", "grok-4", "grok-2-vision"])

# ---------- cache ----------
def _db():
    con = sqlite3.connect(config.CACHE_DB)
    con.execute("create table if not exists llm_cache(key text primary key, response text, model text, ts real)")
    return con

def cache_key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()

def cache_get(key):
    con = _db(); r = con.execute("select response from llm_cache where key=?", (key,)).fetchone(); con.close()
    return json.loads(r[0]) if r else None

def cache_put(key, response, model=""):
    con = _db()
    con.execute("insert or replace into llm_cache values(?,?,?,?)", (key, json.dumps(response), model, time.time()))
    con.commit(); con.close()

class Offline(RuntimeError):
    pass

def chat(messages, *, tools=None, json_mode=False, model=None, temperature=0.2):
    """One chat.completions call, cached. Returns the assistant message as a dict."""
    model = model or (None if config.OFFLINE or not has_key() else text_model())
    key = cache_key(messages, tools, json_mode, model or "any")
    hit = cache_get(key)
    if hit is None and model is None:
        # offline: accept a cached answer from any model for the same input
        hit = _any_model_hit(messages, tools, json_mode)
    if hit is not None:
        return hit
    if config.OFFLINE or not has_key():
        raise Offline("No cached answer and no XAI_API_KEY (or GROK_OFFLINE=1).")
    kw = dict(model=model, messages=messages, temperature=temperature)
    if tools:
        kw["tools"] = tools
    if json_mode:
        kw["response_format"] = {"type": "json_object"}
    r = client().chat.completions.create(**kw)
    m = r.choices[0].message
    out = {"role": "assistant", "content": m.content or ""}
    if getattr(m, "tool_calls", None):
        out["tool_calls"] = [{"id": t.id, "type": "function",
                              "function": {"name": t.function.name, "arguments": t.function.arguments}}
                             for t in m.tool_calls]
    cache_put(key, out, model)
    cache_put(cache_key(messages, tools, json_mode, "any"), out, model)
    return out

def _any_model_hit(messages, tools, json_mode):
    return cache_get(cache_key(messages, tools, json_mode, "any"))
