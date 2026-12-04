#!/usr/bin/env python3
"""启动本机专用的标准 API Mock Client 与 Webhook Mock Receiver。"""

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[3]
HVR_ROOT = PROJECT_ROOT / "instructions" / "hvr"
REQUESTS_ROOT = Path(__file__).resolve().parent / "requests"
MOCK_DATA_DIR = PROJECT_ROOT / "debug_logs" / "hvr_manual"
RUN_ID = re.sub(r"[^A-Za-z0-9]", "", os.getenv("WD_HVR_RUN_ID", "20261203A")).upper()[-12:]
RUN_TAG = "HVR" + RUN_ID
PORT = int(os.getenv("WD_HVR_MOCK_PORT", "18210"))
ODOO_URL = "http://127.0.0.1:8099"
PID_FILE = MOCK_DATA_DIR / "mock_server.pid"
SERVER_LOG = MOCK_DATA_DIR / "mock_server.log"
CLIENT_LOG = MOCK_DATA_DIR / "client_requests.jsonl"
RECEIVER_LOG = MOCK_DATA_DIR / "receiver_requests.jsonl"
CONFIG_LOCK = threading.RLock()
LOG_LOCK = threading.RLock()
SERVER_CONFIG = {"response_mode": "200", "delay_seconds": 65}
ACCESS_TOKEN = ""
TOKEN_EXPIRES_AT = ""


def _credentials_path():
    """返回当前人工 HVR Run 的本机凭据位置。"""
    return MOCK_DATA_DIR / (RUN_TAG + "-credentials.json")


def _read_credential_document():
    """读取仅保存在 debug_logs 的本机凭据，不把内容写入控制台日志。"""
    path = _credentials_path()
    if not path.exists():
        raise RuntimeError("缺少本地测试凭据：请先运行 instructions/hvr/scripts/prepare_manual_hvr.py。")
    return json.loads(path.read_text(encoding="utf-8"))


def _append_jsonl(path, value):
    """以追加方式保存 JSONL 证据，所有调用者必须提供已脱敏的数据。"""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with LOG_LOCK, path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")


def _read_jsonl(path):
    """读取一份本地 JSONL 记录并跳过不完整的末尾行。"""
    if not path.exists():
        return []
    records = []
    with LOG_LOCK:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def _safe_headers(headers):
    """剔除认证、Cookie、Token 和密钥类 Header，仅保留非凭据头。"""
    safe = {}
    for name, value in headers.items():
        lower_name = name.lower()
        if any(marker in lower_name for marker in ("authorization", "token", "secret", "key", "cookie", "credential")):
            safe[name] = "[REDACTED]"
        else:
            safe[name] = value
    return safe


def _registry_routes():
    """从 Order Management 的版本化 Registry 读取 IN01–IN06 路由。"""
    config_path = PROJECT_ROOT / "mymodules" / "wd_order_management" / "config" / "api_core" / "registry.json"
    configuration = json.loads(config_path.read_text(encoding="utf-8"))
    return {
        item["code"]: item["route_path"]
        for item in configuration.get("endpoints", [])
        if item.get("code", "").startswith("IN") and item["code"] in {"IN01", "IN02", "IN03", "IN04", "IN05", "IN06"}
    }


def _placeholder_values():
    """将请求模板占位符映射到当前 Run 的隔离测试编码。"""
    document = _read_credential_document()
    codes = document.get("credentials", {}).get("data_codes", {})
    products = {item["tracking"]: item["code"] for item in codes.get("products", [])}
    return {
        "RUN_TAG": RUN_TAG,
        "PROJECT_CODE": codes.get("project_code", ""),
        "OWNER_CODE": codes.get("owner_code", ""),
        "WAREHOUSE_CODE": codes.get("warehouse_code", ""),
        "WAREHOUSE_STOCK_LOCATION": codes.get("warehouse_stock_location", ""),
        "TRANSFER_LOCATION": codes.get("transfer_location", ""),
        "RECEIPT_CATEGORY_CODE": codes.get("receipt_category_code", ""),
        "DELIVERY_CATEGORY_CODE": codes.get("delivery_category_code", ""),
        "PRODUCT_STD": products.get("none", ""),
        "PRODUCT_LOT": products.get("lot", ""),
        "PRODUCT_SERIAL": products.get("serial", ""),
        "PALLET_A": RUN_TAG + "-PALLET-A",
        "PALLET_B": RUN_TAG + "-PALLET-B",
        "LOT_001": RUN_TAG + "-LOT-001",
        "SERIAL_001": RUN_TAG + "-SN-001",
        "SERIAL_002": RUN_TAG + "-SN-002",
        "SERIAL_003": RUN_TAG + "-SN-003",
        "TODAY": datetime.now().date().isoformat(),
    }


def _replace_tokens(value, mapping):
    """递归替换 JSON 字符串中的人工验收数据占位符。"""
    if isinstance(value, dict):
        return {key: _replace_tokens(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_tokens(item, mapping) for item in value]
    if isinstance(value, str):
        for key, replacement in mapping.items():
            value = value.replace("{{" + key + "}}", str(replacement))
    return value


def _load_templates():
    """读取请求 JSON 模板并结合当前 Run 主数据编码生成可发送报文。"""
    mapping = _placeholder_values()
    result = []
    for path in sorted(REQUESTS_ROOT.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        endpoint_code = path.name.split("_", 1)[0].upper()
        if endpoint_code == "IN05":
            endpoint_code = "IN05"
        result.append({
            "name": path.stem,
            "endpoint_code": endpoint_code,
            "payload": _replace_tokens(payload, mapping),
        })
    return result


def _json_bytes(value):
    """将对象编码为 UTF-8 JSON 响应体。"""
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _odoo_status():
    """检查固定本机 Odoo 地址是否提供登录页。"""
    try:
        with urlopen(ODOO_URL + "/web/login", timeout=3) as response:
            return {"reachable": response.status == 200, "http_status": response.status}
    except (URLError, TimeoutError, OSError) as exception:
        return {"reachable": False, "error": type(exception).__name__}


class HvrMockHandler(BaseHTTPRequestHandler):
    """提供人工 API Client 页面、固定 Odoo 代理及本地 Webhook Receiver。"""

    server_version = "HVRLocalMock/1.0"

    def log_message(self, fmt, *args):
        """抑制可能包含请求路径或数据的默认访问日志。"""
        return

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        """发送带有明确长度和本机内容类型的 HTTP 响应。"""
        if isinstance(body, bytes):
            raw = body
        elif isinstance(body, str):
            raw = body.encode("utf-8")
        else:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self):
        """读取受大小限制的 JSON 请求对象。"""
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 1_000_000:
            raise ValueError("请求体必须是 1 MB 以内的 JSON。")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        """提供静态操作页、请求模板和接收记录。"""
        if self.path in ("/", "/client"):
            self._send(200, CLIENT_HTML, "text/html; charset=utf-8")
        elif self.path == "/receiver":
            self._send(200, RECEIVER_HTML, "text/html; charset=utf-8")
        elif self.path == "/api/status":
            document = _read_credential_document()
            self._send(200, {
                "mock": "ready",
                "database": document.get("database"),
                "run_id": document.get("run_id"),
                "odoo": _odoo_status(),
                "receiver_count": len(_read_jsonl(RECEIVER_LOG)),
            })
        elif self.path == "/api/templates":
            self._send(200, {"templates": _load_templates(), "routes": _registry_routes()})
        elif self.path == "/api/client/logs":
            self._send(200, {"records": _read_jsonl(CLIENT_LOG)})
        elif self.path == "/api/receiver/records":
            self._send(200, {"records": _read_jsonl(RECEIVER_LOG)})
        elif self.path == "/api/receiver/settings":
            with CONFIG_LOCK:
                self._send(200, dict(SERVER_CONFIG))
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        """处理 Token、入站 API 转发、接收模式调整及 Webhook 到达请求。"""
        if self.path == "/receiver/events":
            self._receive_webhook()
            return
        try:
            body = self._read_json()
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exception:
            self._send(400, {"error": "invalid_json", "message": str(exception)})
            return
        if self.path == "/api/token":
            self._issue_token()
        elif self.path == "/api/request":
            self._proxy_api_request(body)
        elif self.path == "/api/receiver/settings":
            mode = body.get("response_mode")
            delay = body.get("delay_seconds", 65)
            if mode not in {"200", "400", "503", "read_timeout"} or not isinstance(delay, int) or delay < 1 or delay > 600:
                self._send(400, {"error": "invalid_receiver_settings"})
                return
            with CONFIG_LOCK:
                SERVER_CONFIG.update({"response_mode": mode, "delay_seconds": delay})
                result = dict(SERVER_CONFIG)
            self._send(200, result)
        elif self.path == "/api/receiver/clear":
            with LOG_LOCK:
                RECEIVER_LOG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                RECEIVER_LOG.write_text("", encoding="utf-8")
            self._send(200, {"cleared": True})
        else:
            self._send(404, {"error": "not_found"})

    def _issue_token(self):
        """使用本地 API Key/Secret 获取 Token，并仅向浏览器返回有效期元数据。"""
        global ACCESS_TOKEN, TOKEN_EXPIRES_AT
        credentials = _read_credential_document()["credentials"]
        payload = {"api_key": credentials["api_key"], "api_secret": credentials["api_secret"]}
        request = Request(
            ODOO_URL + "/wd_api/v1/auth/token",
            data=_json_bytes(payload),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        started = time.monotonic()
        try:
            with urlopen(request, timeout=20) as response:
                status = response.status
                response_text = response.read().decode("utf-8", "replace")
        except HTTPError as exception:
            status = exception.code
            response_text = exception.read().decode("utf-8", "replace")
        except (URLError, TimeoutError, OSError) as exception:
            status = 0
            response_text = json.dumps({"error": type(exception).__name__})
        try:
            result = json.loads(response_text)
        except json.JSONDecodeError:
            result = {"raw": response_text}
        ACCESS_TOKEN = result.get("access_token", "") if status < 400 else ""
        TOKEN_EXPIRES_AT = result.get("expires_at", "") if status < 400 else ""
        safe_response = dict(result) if isinstance(result, dict) else {"data": result}
        if "access_token" in safe_response:
            safe_response["access_token"] = "[REDACTED]"
        _append_jsonl(CLIENT_LOG, {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "kind": "token_request",
            "method": "POST",
            "path": "/wd_api/v1/auth/token",
            "request_payload": {"api_key": "[REDACTED]", "api_secret": "[REDACTED]"},
            "http_status": status,
            "response_payload": safe_response,
            "duration_ms": round((time.monotonic() - started) * 1000, 1),
        })
        self._send(status if status else 502, {
            "token_ready": bool(ACCESS_TOKEN),
            "token_type": result.get("token_type") if isinstance(result, dict) else None,
            "expires_at": TOKEN_EXPIRES_AT or None,
            "http_status": status,
            "response": safe_response,
        })

    def _proxy_api_request(self, body):
        """将用户编辑的 JSON 发送到 Registry 固定路由，并隐藏 Bearer Token。"""
        if not ACCESS_TOKEN:
            self._send(409, {"error": "token_required", "message": "请先获取 Token。"})
            return
        endpoint_code = body.get("endpoint_code")
        payload = body.get("payload")
        idempotency_key = str(body.get("idempotency_key") or "").strip()
        routes = _registry_routes()
        if endpoint_code not in routes or not isinstance(payload, dict):
            self._send(400, {"error": "invalid_endpoint_or_payload"})
            return
        if endpoint_code != "IN06" and not idempotency_key:
            self._send(400, {"error": "idempotency_key_required"})
            return
        headers = {
            "Authorization": "Bearer " + ACCESS_TOKEN,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "WD-HVR-Mock-Client/1.0",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        path = routes[endpoint_code]
        outbound = Request(ODOO_URL + path, data=_json_bytes(payload), headers=headers, method="POST")
        started = time.monotonic()
        try:
            with urlopen(outbound, timeout=35) as response:
                status = response.status
                response_text = response.read().decode("utf-8", "replace")
        except HTTPError as exception:
            status = exception.code
            response_text = exception.read().decode("utf-8", "replace")
        except (URLError, TimeoutError, OSError) as exception:
            status = 0
            response_text = json.dumps({"error": type(exception).__name__, "message": str(exception)})
        try:
            response_body = json.loads(response_text)
        except json.JSONDecodeError:
            response_body = {"raw": response_text}
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "kind": "inbound_api",
            "endpoint_code": endpoint_code,
            "method": "POST",
            "path": path,
            "headers": {"Authorization": "[REDACTED]", "Content-Type": "application/json",
                        "Idempotency-Key": idempotency_key or None},
            "request_payload": payload,
            "http_status": status,
            "response_payload": response_body,
            "duration_ms": round((time.monotonic() - started) * 1000, 1),
        }
        _append_jsonl(CLIENT_LOG, record)
        self._send(status if status else 502, record)

    def _receive_webhook(self):
        """记录真实到达的 Webhook Payload，并按可切换模式返回本地模拟结果。"""
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                raise ValueError("Webhook 请求体必须是 1 MB 以内的 JSON。")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exception:
            self._send(400, {"error": "invalid_json", "message": str(exception)})
            return
        with CONFIG_LOCK:
            mode = SERVER_CONFIG["response_mode"]
            delay = SERVER_CONFIG["delay_seconds"]
        records = _read_jsonl(RECEIVER_LOG)
        record = {
            "received_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "sequence": len(records) + 1,
            "method": self.command,
            "path": self.path,
            "headers": _safe_headers(self.headers),
            "payload": payload,
            "response_mode": mode,
            "simulated_delay_seconds": delay if mode == "read_timeout" else 0,
            "response_http_status": {"200": 200, "400": 400, "503": 503, "read_timeout": None}[mode],
        }
        _append_jsonl(RECEIVER_LOG, record)
        if mode == "read_timeout":
            # 等待时间长于订阅的 60 秒读取超时；服务端仍记录到达事实，Core 会按 UNKNOWN 处理。
            time.sleep(delay)
            try:
                self._send(200, {"accepted": True, "mock": True, "late_response": True})
            except (BrokenPipeError, ConnectionResetError):
                pass
        elif mode == "400":
            self._send(400, {"accepted": False, "mock": True, "error": "manual mock rejection"})
        elif mode == "503":
            self._send(503, {"accepted": False, "mock": True, "error": "manual mock unavailable"})
        else:
            self._send(200, {"accepted": True, "mock": True, "sequence": record["sequence"]})


CLIENT_HTML = r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>WD HVR Mock Client</title>
<style>body{font:15px system-ui;margin:28px auto;max-width:1100px;padding:0 18px;color:#18212f}button,select,input{padding:8px;margin:4px}textarea{width:100%;height:440px;font:13px ui-monospace,monospace}pre{white-space:pre-wrap;background:#f3f5f8;padding:14px;max-height:420px;overflow:auto}.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.card{border:1px solid #d8dee8;border-radius:8px;padding:16px;margin:12px 0}.muted{color:#5c6675}</style>
<h1>项目负责人 HVR · Mock Client</h1><p class="muted">请求只转发到本机 Odoo 8099。凭据和 Bearer Token 不显示、不写入浏览器日志。</p>
<div class="card row"><button id="token">获取 / 刷新 Token</button><span id="tokenState">尚未获取 Token</span><a href="/receiver" target="_blank">打开 Mock Receiver</a><span id="health"></span></div>
<div class="card"><div class="row"><label>请求模板 <select id="template"></select></label><label>Endpoint <select id="endpoint"></select></label><label>Idempotency-Key <input id="idem" size="46"></label><button id="newKey">生成新 Key</button></div><p class="muted">IN01–IN05 每个写入请求都需要 Idempotency-Key。要验证重复请求，请保持相同 Key 和相同 JSON；IN06 查询不发送幂等头。</p><textarea id="payload" spellcheck="false"></textarea><div class="row"><button id="send">发送 HTTP 请求</button><button id="logs">刷新本地调用记录</button></div></div>
<div class="card"><h2>本次 HTTP 结果</h2><pre id="result">尚无请求</pre></div><div class="card"><h2>Client 调用记录（认证头已脱敏）</h2><pre id="history">尚无记录</pre></div>
<script>
const $=id=>document.getElementById(id);let templates=[];let routes={};
function pretty(value){return JSON.stringify(value,null,2)}
function newKey(){ $('idem').value='hvr-manual-'+Date.now()+'-'+Math.random().toString(16).slice(2,8); }
async function loadTemplates(){let r=await fetch('/api/templates');let j=await r.json();templates=j.templates||[];routes=j.routes||{};templates.forEach((t,i)=>{$('template').add(new Option(t.name+' ('+t.endpoint_code+')',i));});Object.keys(routes).forEach(c=>$('endpoint').add(new Option(c+' '+routes[c],c)));$('template').onchange=()=>{let t=templates[+$('template').value];$('endpoint').value=t.endpoint_code;$('payload').value=pretty(t.payload);newKey();};$('template').dispatchEvent(new Event('change'));}
async function call(path,body){let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});let j=await r.json();return {status:r.status,body:j};}
$('token').onclick=async()=>{ $('tokenState').textContent='正在获取 Token…';let r=await call('/api/token');$('tokenState').textContent=r.body.token_ready?'Token 已就绪 · 有效期至 '+r.body.expires_at:'Token 获取失败 · HTTP '+r.status;$('result').textContent=pretty(r);};
$('newKey').onclick=newKey;
$('send').onclick=async()=>{try{let payload=JSON.parse($('payload').value);if($('endpoint').value!=='IN06'&&!$('idem').value.trim())newKey();$('result').textContent='请求中…';let r=await call('/api/request',{endpoint_code:$('endpoint').value,payload,idempotency_key:$('idem').value});$('result').textContent=pretty(r);await refreshLogs();}catch(e){$('result').textContent='JSON 格式错误：'+e.message;}};
async function refreshLogs(){let r=await fetch('/api/client/logs');$('history').textContent=pretty((await r.json()).records||[]);}
$('logs').onclick=refreshLogs;
async function health(){try{let s=await(await fetch('/api/status')).json();$('health').textContent='DB '+s.database+' · Odoo '+(s.odoo.reachable?'可连接':'未连接')+' · Mock Receiver 已启动';}catch(e){$('health').textContent='环境状态读取失败';}}
loadTemplates();refreshLogs();health();
</script></html>'''


RECEIVER_HTML = r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>WD HVR Mock Receiver</title>
<style>body{font:15px system-ui;margin:28px auto;max-width:1100px;padding:0 18px;color:#18212f}button,select,input{padding:8px;margin:4px}pre{white-space:pre-wrap;background:#f3f5f8;padding:12px;max-height:430px;overflow:auto}.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.card{border:1px solid #d8dee8;border-radius:8px;padding:16px;margin:12px 0}.muted{color:#5c6675}</style>
<h1>Webhook Mock Receiver</h1><p class="muted">仅监听 127.0.0.1。接收 Header 中的 Authorization、Token、Secret、Cookie 等值会脱敏后保存。</p>
<div class="card row"><label>响应模式 <select id="mode"><option value="200">HTTP 200 · 正常接收</option><option value="400">HTTP 400 · 明确失败</option><option value="503">HTTP 503 · 结果未知（Core 按 5xx 规则）</option><option value="read_timeout">Read Timeout · 读取超时</option></select></label><label>超时延迟（秒）<input id="delay" type="number" min="1" max="600" value="65"></label><button id="save">应用模式</button><button id="refresh">刷新记录</button><button id="clear">清理 Mock 接收记录</button><span id="state"></span></div>
<div class="card"><h2>实际接收记录 / Payload / 脱敏 Header</h2><pre id="records">尚无接收记录</pre></div><p><a href="/client">返回 Mock Client</a></p>
<script>const $=id=>document.getElementById(id);const pretty=x=>JSON.stringify(x,null,2);async function load(){let r=await fetch('/api/receiver/records');let j=await r.json();$('records').textContent=pretty(j.records||[]);$('state').textContent='当前共 '+(j.records||[]).length+' 次接收';let c=await(await fetch('/api/receiver/settings')).json();$('mode').value=c.response_mode;$('delay').value=c.delay_seconds;} $('save').onclick=async()=>{let r=await fetch('/api/receiver/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({response_mode:$('mode').value,delay_seconds:Number($('delay').value)})});$('state').textContent=pretty(await r.json());};$('refresh').onclick=load;$('clear').onclick=async()=>{if(confirm('只清理本地 Mock Receiver 接收记录；是否继续？')){await fetch('/api/receiver/clear',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});await load();}};load();setInterval(load,5000);</script></html>'''


def _serve():
    """只在回环地址提供人工验收 Mock，避免意外暴露到局域网。"""
    server = ThreadingHTTPServer(("127.0.0.1", PORT), HvrMockHandler)
    PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    os.chmod(PID_FILE, 0o600)
    print("HVR Mock listening on http://127.0.0.1:%s" % PORT, flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
        if PID_FILE.exists():
            PID_FILE.unlink()


def _running_pid():
    """读取 PID 文件并确认本机 Mock 进程仍然存在。"""
    try:
        pid = int(PID_FILE.read_text(encoding="ascii").strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def _status():
    """以 JSON 显示 Mock、Odoo 和接收记录的运行情况。"""
    pid = _running_pid()
    status = {
        "mock_running": bool(pid),
        "mock_pid": pid,
        "mock_url": "http://127.0.0.1:%s/client" % PORT,
        "receiver_url": "http://127.0.0.1:%s/receiver" % PORT,
        "odoo": _odoo_status(),
        "receiver_count": len(_read_jsonl(RECEIVER_LOG)),
        "credential_file_exists": _credentials_path().exists(),
    }
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return status


def _start():
    """将 Mock 以脱离终端的本地进程启动并验证状态。"""
    if _running_pid():
        _status()
        return
    MOCK_DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    log_handle = SERVER_LOG.open("a", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "serve"],
        cwd=str(PROJECT_ROOT), stdin=subprocess.DEVNULL, stdout=log_handle,
        stderr=subprocess.STDOUT, start_new_session=True,
    )
    log_handle.close()
    for _ in range(20):
        if _running_pid() == process.pid:
            _status()
            return
        time.sleep(0.15)
    raise SystemExit("Mock 未能启动，请查看 debug_logs/hvr_manual/mock_server.log。")


def _stop():
    """仅停止 PID 文件标记的本地 Mock 进程。"""
    pid = _running_pid()
    if not pid:
        print("Mock 未运行。")
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(20):
        if not _running_pid():
            print("Mock 已停止。")
            return
        time.sleep(0.1)
    print("已向 Mock 发送停止信号；进程仍在退出。")


def _clear():
    """清空 Mock Receiver 记录，不改动 Odoo Event、Delivery 或 API Log。"""
    MOCK_DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    RECEIVER_LOG.write_text("", encoding="utf-8")
    print("Mock Receiver 接收记录已清空；Odoo 审计记录未修改。")


def main():
    """解析启动、停止、状态和清理命令。"""
    parser = argparse.ArgumentParser(description="WD HVR local Mock Client/Receiver")
    parser.add_argument("command", choices=("start", "stop", "status", "clear", "serve"))
    args = parser.parse_args()
    if args.command == "start":
        _start()
    elif args.command == "stop":
        _stop()
    elif args.command == "status":
        _status()
    elif args.command == "clear":
        _clear()
    elif args.command == "serve":
        _serve()


if __name__ == "__main__":
    main()
