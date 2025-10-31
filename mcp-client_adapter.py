# mcp-client_adapter.py
# uvicorn mcp-client_adapter:app --host 0.0.0.0 --port 8000

import asyncio, json, os, sys, uuid, threading, subprocess
from typing import Dict, Any
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

SERVER_PATH = os.path.abspath("mcp-server.py")

app = FastAPI(title="MCP Adapter")

proc = None
pending: Dict[str, asyncio.Future] = {}
stdout_task_created = False
initialized = False

class CallBody(BaseModel):
    arguments: Dict[str, Any] = {}

def _spawn_server():
    global proc
    if proc and proc.poll() is None:
        return
    proc = subprocess.Popen(
        [sys.executable, SERVER_PATH],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1
    )

def _reader_loop(loop: asyncio.AbstractEventLoop):
    # อ่าน stdout ของ MCP server แล้วส่งผลให้ future ตาม id
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        msg_id = msg.get("id")
        if msg_id and msg_id in pending:
            fut = pending.pop(msg_id)
            loop.call_soon_threadsafe(fut.set_result, msg)

def _send(msg: dict):
    wire = json.dumps(msg) + "\n"
    proc.stdin.write(wire)
    proc.stdin.flush()

async def send_request(method: str, params: dict | None = None) -> dict:
    # ส่ง JSON-RPC แล้วรอผลลัพธ์
    req_id = str(uuid.uuid4())
    fut: asyncio.Future = asyncio.get_event_loop().create_future()
    pending[req_id] = fut
    _send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
    return await asyncio.wait_for(fut, timeout=30)

def send_notification(method: str, params: dict | None = None):
    _send({"jsonrpc": "2.0", "method": method, "params": params or {}})

async def ensure_started_and_initialized():
    global stdout_task_created, initialized
    _spawn_server()
    if not stdout_task_created:
        loop = asyncio.get_event_loop()
        t = threading.Thread(target=_reader_loop, args=(loop,), daemon=True)
        t.start()
        stdout_task_created = True
    if not initialized:
        # 1) initialize
        r = await send_request("initialize", {
            "protocolVersion": "2024-11-05",
            "clientInfo": {"name": "http-adapter", "version": "0.1"},
            "capabilities": {}
        })
        # 2) notifications/initialized
        send_notification("notifications/initialized")
        initialized = True

@app.on_event("startup")
async def on_startup():
    await ensure_started_and_initialized()

@app.get("/tools")
async def list_tools():
    await ensure_started_and_initialized()
    resp = await send_request("tools/list", {"cursor": None})
    # ส่งผลลัพธ์ JSON ตรงๆ ให้ฝั่งรีโมต
    return resp

@app.post("/tools/{name}")
async def call_tool(name: str, body: CallBody):
    await ensure_started_and_initialized()
    resp = await send_request("tools/call", {"name": name, "arguments": body.arguments})
    # คุณจะ return เฉพาะ result ก็ได้ ถ้าอยากให้สวยขึ้น:
    if "result" in resp:
        return resp["result"]
    return resp

@app.on_event("shutdown")
def on_shutdown():
    try:
        if proc and proc.stdin:
            proc.stdin.close()   # ส่ง EOF ให้เซิร์ฟเวอร์ปิดอย่างสุภาพ
    except Exception:
        pass
    if proc:
        try:
            proc.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc.terminate()
