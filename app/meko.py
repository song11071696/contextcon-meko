"""Minimal Meko MCP client (JSON-RPC over streamable HTTP).

The API key is read from MEKO_API_KEY (server side only). If it is not set, calls fail with a clear MekoError
unless ALLOW_KEYLESS=1 is set (explicit opt-in for setups where an outbound gateway injects the Authorization header).
"""
import json, os, time, itertools, requests

MEKO_URL = os.environ.get("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp")
_ids = itertools.count(1)


class MekoError(RuntimeError):
    pass


class Meko:
    def __init__(self, url=MEKO_URL, api_key=None, log=None):
        self.url = url
        self.api_key = api_key if api_key is not None else os.environ.get("MEKO_API_KEY")
        self.log = log  # optional callable(tool, args, result, ms)
        self.calls = []  # (tool, ms)

    def _post(self, body):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        elif os.environ.get("ALLOW_KEYLESS") != "1":
            raise MekoError("MEKO_API_KEY is not set (Meko Cloud > Settings > API Keys). Set it in the server environment, "
                            "or ALLOW_KEYLESS=1 only if an outbound gateway injects the Authorization header.")
        r = requests.post(self.url, headers=h, data=json.dumps(body), timeout=120)
        r.raise_for_status()
        txt = r.text
        if txt.lstrip().startswith("{"):
            return json.loads(txt)
        msg = None
        for line in txt.splitlines():
            if line.startswith("data:"):
                d = json.loads(line[5:].strip())
                if d.get("id") == body.get("id"):
                    msg = d
        if msg is None:
            raise MekoError(f"no response in stream: {txt[:300]}")
        return msg

    def call(self, tool, **args):
        args = {k: v for k, v in args.items() if v is not None}
        t0 = time.time()
        msg = self._post({"jsonrpc": "2.0", "id": next(_ids), "method": "tools/call",
                          "params": {"name": tool, "arguments": args}})
        ms = int((time.time() - t0) * 1000)
        if "error" in msg:
            raise MekoError(f"{tool}: {msg['error']}")
        res = msg["result"]
        out = None
        if res.get("structuredContent") is not None:
            out = res["structuredContent"]
            if isinstance(out, dict) and set(out) == {"result"}:
                out = out["result"]
        if out is None:
            texts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
            joined = "\n".join(texts)
            try:
                out = json.loads(joined)
            except Exception:
                out = joined
        if isinstance(out, str):
            try:
                out = json.loads(out)
            except Exception:
                pass
        if res.get("isError"):
            raise MekoError(f"{tool}: {str(out)[:500]}")
        self.calls.append((tool, ms))
        if self.log:
            self.log(tool, args, out, ms)
        return out


def upload_kb_file(m, path, conversation_id, datapack_id, agent_id=None):
    """Upload one file to the datapack knowledge base via presigned S3 POST."""
    import hashlib, base64
    data = open(path, "rb").read()
    h = hashlib.sha256(data).hexdigest()
    r = m.call("knowledgebase_upload_document", filename=os.path.basename(path), size=len(data),
               content_hash=h, conversation_id=conversation_id, datapack_id=datapack_id,
               content_head_base64=base64.b64encode(data[:3072]).decode(), agent_id=agent_id)
    if isinstance(r, dict) and r.get("already_uploaded"):
        return r
    fields = r["fields"]
    files = [(k, (None, v)) for k, v in fields.items()] + [("file", (os.path.basename(path), data))]
    up = requests.post(r["url"], files=files, timeout=60)
    if up.status_code >= 300:
        raise MekoError(f"S3 upload failed {up.status_code}: {up.text[:300]}")
    r["s3_status"] = up.status_code
    return r
