"""Small, dependency-free HTTP helpers for the USGS Water Data OGC API.

Only https://api.waterdata.usgs.gov is allowed, so a model that is given the
http_get tool cannot be sent anywhere else by accident.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.waterdata.usgs.gov/ogcapi/v1"
ALLOWED_HOSTS = {"api.waterdata.usgs.gov"}
USER_AGENT = "agent-skill-pack-harness/0.1 (unofficial personal project; not affiliated with USGS)"
MAX_CHARS = 30000


def normalize_url(url: str) -> str:
    """Percent-encode characters such as spaces and quotes, keep existing %XX escapes."""
    return urllib.parse.quote(url.strip(), safe="%/:?&=,;@!$'()*+~#[]-._")


def check_url(url: str) -> str:
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError("only https://api.waterdata.usgs.gov URLs are allowed")
    return url


def http_get(url: str, timeout: int = 40, max_chars: int = MAX_CHARS, opener=None) -> dict:
    """GET a URL. Returns {"status", "body", "truncated"}. HTTP errors are returned, not raised."""
    url = check_url(normalize_url(url))
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    key = os.environ.get("USGS_API_KEY", "").strip()   # optional free key from api.data.gov
    if key:
        headers["X-Api-Key"] = key
    request = urllib.request.Request(url, headers=headers)
    open_fn = opener or urllib.request.urlopen
    for attempt in range(3):
        try:
            with open_fn(request, timeout=timeout) as resp:
                status, body = resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            status, body = err.code, err.read().decode("utf-8", "replace")
        if status != 429 or attempt == 2:
            break
        time.sleep(5 * (attempt + 1))   # rate limited: wait and try again, gently
    truncated = len(body) > max_chars
    return {"status": status, "body": body[:max_chars], "truncated": truncated}


def tool_http_get(url: str) -> str:
    """The tool a model sees. Always returns text, never raises."""
    try:
        result = http_get(url)
    except ValueError as err:
        return json.dumps({"error": str(err)})
    except Exception as err:  # network problems and similar
        return json.dumps({"error": "request failed: %s" % err})
    note = "\n[response cut off at %d characters]" % MAX_CHARS if result["truncated"] else ""
    return "HTTP %d\n%s%s" % (result["status"], result["body"], note)


def get_json(path: str, **params):
    """Reference-side helper. path is '/collections/...' or a full URL (for next links)."""
    url = path if path.startswith("http") else BASE + path
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    result = http_get(url, max_chars=50_000_000)
    if result["status"] != 200:
        raise RuntimeError("HTTP %d for %s: %s" % (result["status"], url, result["body"][:200]))
    return json.loads(result["body"])


def all_features(path: str, fetch=get_json, **params):
    """Fetch every feature, following rel=next links."""
    params = dict(params)
    params.setdefault("f", "json")
    params.setdefault("skipGeometry", "true")
    params.setdefault("limit", 50000)
    data = fetch(path, **params)
    features = list(data.get("features", []))
    while True:
        nxt = [l["href"] for l in data.get("links", []) if l.get("rel") == "next"]
        if not nxt or not data.get("features"):
            break
        data = fetch(nxt[0])
        features.extend(data.get("features", []))
    return features
