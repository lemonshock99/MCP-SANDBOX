import subprocess, sys, json, uuid, threading, os, time

SERVER_PATH = os.path.abspath("mcp-server.py")

pending = {}  # id -> description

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

def listen_stdout():
    for line in proc.stdout:
        line = line.rstrip()
        print("📩 STDOUT:", line)
        # พยายาม parse JSON และจับคู่ request
        try:
            msg = json.loads(line)
            msg_id = msg.get("id")
            if msg_id in pending:
                print(f"✅ Response for: {pending[msg_id]}")
                del pending[msg_id]
        except Exception:
            pass

def listen_stderr():
    for line in proc.stderr:
        print("⚠️ STDERR:", line.rstrip())

threading.Thread(target=listen_stdout, daemon=True).start()
threading.Thread(target=listen_stderr, daemon=True).start()

def send_request(description: str, method: str, params=None) -> str:
    msg_id = str(uuid.uuid4())
    pending[msg_id] = description
    msg = {"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}}
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    return msg_id

def send_notification(method: str, params=None):
    msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()

# ✅ 1) Initialize
send_request("initialize", "initialize", {
    "protocolVersion": "2024-11-05",
    "clientInfo": {"name": "local-python-client", "version": "0.1"},
    "capabilities": {}
})

# ✅ 2) Notification
send_notification("notifications/initialized")

# ✅ 3) List tools
send_request("list tools", "tools/list", {"cursor": None})

time.sleep(0.2)

# ✅ 4) Call tool: magic_echo
send_request("call magic_echo", "tools/call", {
    "name": "magic_echo",
    "arguments": {"text": "hello MCP!"}
})

# ✅ 5) Call tool: sum_and_avg
send_request("sum_and_avg", "tools/call", {
    "name": "sum_and_avg",
    "arguments": {"values": [1, 2, 3, 4, 5]}
})



input("\nกด Enter เพื่อปิดโปรแกรม...\n")

# ✅ 5) Shutdown politely
try:
    proc.stdin.close()           # ส่ง EOF ให้ server
except Exception:
    pass

try:
    proc.wait(timeout=1.5)       # รอให้ปิดเอง
except subprocess.TimeoutExpired:
    proc.terminate()             # ขอให้ปิด
    try:
        proc.wait(timeout=1.5)
    except subprocess.TimeoutExpired:
        proc.kill()  
print("👋 MCP server terminated")
