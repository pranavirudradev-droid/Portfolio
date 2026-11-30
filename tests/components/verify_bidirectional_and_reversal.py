import subprocess
import urllib.request
import json
import time
import socket
import os
import struct
import base64

def ws_connect(ws_url):
    url_parts = ws_url.replace("ws://", "").split("/", 1)
    host_port = url_parts[0].split(":")
    host = host_port[0]
    port = int(host_port[1])
    path = "/" + url_parts[1]

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect((host, port))
    sec_key = base64.b64encode(os.urandom(16)).decode('utf-8')
    headers = [
        f"GET {path} HTTP/1.1",
        f"Host: {host}:{port}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {sec_key}",
        "Sec-WebSocket-Version: 13",
        "\r\n"
    ]
    s.sendall("\r\n".join(headers).encode('utf-8'))
    resp = b""
    while b"\r\n\r\n" not in resp:
        chunk = s.recv(4096)
        if not chunk:
            break
        resp += chunk
    return s

def ws_send(s, msg):
    data = msg.encode('utf-8')
    frame = bytearray([0x81])
    length = len(data)
    if length < 126:
        frame.append(0x80 | length)
    elif length < 65536:
        frame.append(0x80 | 126)
        frame.extend(struct.pack('>H', length))
    else:
        frame.append(0x80 | 127)
        frame.extend(struct.pack('>Q', length))
    mask = os.urandom(4)
    frame.extend(mask)
    masked_data = bytearray(len(data))
    for i in range(len(data)):
        masked_data[i] = data[i] ^ mask[i % 4]
    frame.extend(masked_data)
    s.sendall(frame)

def ws_recv(s):
    header = s.recv(2)
    if not header:
        return None
    b1, b2 = header
    payload_len = b2 & 0x7f
    if payload_len == 126:
        payload_len = struct.unpack('>H', s.recv(2))[0]
    elif payload_len == 127:
        payload_len = struct.unpack('>Q', s.recv(8))[0]
    data = b""
    while len(data) < payload_len:
        chunk = s.recv(payload_len - len(data))
        if not chunk:
            break
        data += chunk
    return data.decode('utf-8', errors='ignore')

def run_test():
    user_data = "/tmp/chrome_test_profile_bidirectional"
    os.makedirs(user_data, exist_ok=True)
    chrome_cmd = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "--headless=new",
        f"--user-data-dir={user_data}",
        "--remote-debugging-port=9446",
        "--remote-allow-origins=*",
        "--disable-extensions",
        "--disable-gpu",
        "--no-sandbox",
        "--window-size=1440,900"
    ]
    proc = subprocess.Popen(chrome_cmd)
    try:
        ws_url = None
        for _ in range(15):
            time.sleep(0.5)
            try:
                req = urllib.request.Request("http://127.0.0.1:9446/json/list")
                resp = urllib.request.urlopen(req)
                targets = json.loads(resp.read().decode('utf-8'))
                for t in targets:
                    if t.get('type') == 'page':
                        ws_url = t.get('webSocketDebuggerUrl')
                        break
                if ws_url:
                    break
            except Exception:
                pass

        if not ws_url:
            raise RuntimeError("Failed to obtain Chrome page debugger URL")

        s = ws_connect(ws_url)
        msg_id = 1
        def send_cmd(method, params=None):
            nonlocal msg_id
            msg_id += 1
            cmd = {"id": msg_id, "method": method}
            if params:
                cmd["params"] = params
            ws_send(s, json.dumps(cmd))
            while True:
                raw = ws_recv(s)
                if not raw:
                    return None
                r = json.loads(raw)
                if r.get('id') == msg_id:
                    return r.get('result', {})

        def eval_js(expr):
            res = send_cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True})
            return res.get('result', {}).get('value')

        send_cmd("Page.navigate", {"url": "http://localhost:8000/"})
        time.sleep(2.0)

        print("\n=== TEST 1: Immediate First Scroll Reliability ===")
        # Check initial state
        pinned = eval_js("document.documentElement.classList.contains('is-hero-pinned') && document.body.classList.contains('is-hero-pinned')")
        assert pinned, "Landing page must be statically pinned on load"
        # Dispatch 1 single wheel notch (deltaY=25)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 25, cancelable: true }))")
        time.sleep(0.1)
        transitioning = eval_js("document.getElementById('zoomWorld0').classList.contains('is-active')")
        print(f"  First scroll immediately engaged world transition: {transitioning}")
        time.sleep(1.3)
        curr = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
        print(f"  World after first scroll: {curr} (Expected: zoomWorld1)")
        assert curr == "zoomWorld1", f"Expected zoomWorld1 on first scroll, got {curr}"
        print("  [PASS] First scroll reliably advanced Wave -> Ant on single gesture!")

        print("\n=== TEST 2: Mid-Transition Reversal (Turnaround without jumping) ===")
        # Start transition from 1 -> 2 (Ant -> Water)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 30, cancelable: true }))")
        time.sleep(0.3)
        # Mid-flight: send reverse scroll UP (deltaY = -40)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -40, cancelable: true }))")
        time.sleep(1.4)
        curr_after_rev = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
        y_rev = eval_js("window.scrollY")
        print(f"  After mid-transition reversal: active world = {curr_after_rev}, scrollY = {y_rev}")
        assert curr_after_rev == "zoomWorld1", f"Expected reversed back to zoomWorld1, got {curr_after_rev}"
        assert y_rev == 0, f"Expected scrollY = 0, got {y_rev}"
        print("  [PASS] Mid-transition reversal gracefully curved back to previous world!")

        print("\n=== TEST 3: Multi-Step Reverse Sequence (Ant -> Wave) ===")
        # At zoomWorld1, scroll UP to return to zoomWorld0 (Wave)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -35, cancelable: true }))")
        time.sleep(1.4)
        curr_wave = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
        print(f"  After reverse scroll UP: active world = {curr_wave} (Expected: zoomWorld0)")
        assert curr_wave == "zoomWorld0", f"Expected zoomWorld0, got {curr_wave}"
        print("  [PASS] Reverse scroll UP smoothly returned to Wave (zoomWorld0) along exact reverse trajectory!")

        print("\n=== ALL BIDIRECTIONAL & REVERSAL TESTS PASSED! ===")
    finally:
        proc.terminate()

if __name__ == "__main__":
    run_test()
