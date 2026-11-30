import subprocess
import time
import json
import socket
import os
import sys
import struct
import base64
import urllib.request

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT = 9568

def ws_connect(url):
    parts = url.replace("ws://", "").split("/")
    host, port = parts[0].split(":")
    path = "/" + "/".join(parts[1:])
    s = socket.create_connection((host, int(port)), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Upgrade: websocket\r\n"
        f"Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\n\r\n"
    )
    s.sendall(req.encode())
    res = b""
    while b"\r\n\r\n" not in res:
        res += s.recv(1024)
    return s

def ws_send(s, data):
    payload = data.encode('utf-8')
    length = len(payload)
    frame = bytearray([0x81])
    mask = os.urandom(4)
    if length <= 125:
        frame.append(0x80 | length)
    elif length <= 65535:
        frame.append(0x80 | 126)
        frame.extend(struct.pack("!H", length))
    else:
        frame.append(0x80 | 127)
        frame.extend(struct.pack("!Q", length))
    frame.extend(mask)
    masked = bytearray(payload[i] ^ mask[i % 4] for i in range(length))
    frame.extend(masked)
    s.sendall(frame)

def ws_recv(s):
    def read_exact(n):
        buf = b""
        while len(buf) < n:
            chunk = s.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Connection closed")
            buf += chunk
        return buf
    h = read_exact(2)
    b1, b2 = h[0], h[1]
    is_masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", read_exact(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", read_exact(8))[0]
    mask = read_exact(4) if is_masked else None
    data = read_exact(length)
    if is_masked:
        data = bytes(data[i] ^ mask[i % 4] for i in range(length))
    return data.decode('utf-8', errors='ignore')

def main():
    profile_dir = f"/tmp/chrome_inspect_about_{int(time.time())}"
    chrome_cmd = [
        CHROME_BIN,
        "--headless=new",
        f"--remote-debugging-port={PORT}",
        f"--user-data-dir={profile_dir}",
        "--disable-gpu",
        "--no-sandbox",
        "--window-size=1440,900"
    ]
    proc = subprocess.Popen(chrome_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        ws_url = None
        for _ in range(50):
            time.sleep(0.1)
            try:
                raw = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json").read().decode()
                targets = json.loads(raw)
                for t in targets:
                    if t.get('type') == 'page':
                        ws_url = t.get('webSocketDebuggerUrl')
                        break
                if ws_url:
                    break
            except Exception:
                pass
        if not ws_url:
            raise RuntimeError("Failed to obtain page debugger URL")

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
                if r.get("id") == msg_id:
                    return r.get("result", {})

        send_cmd("Page.enable")
        send_cmd("Runtime.enable")
        send_cmd("Page.navigate", {"url": "http://localhost:8000/about/"})
        time.sleep(1.5)

        res = send_cmd("Runtime.evaluate", {
            "expression": """(() => {
                const grid = document.querySelector('.skills-grid');
                const strengths = document.getElementById('my-strengths');
                const cross = document.querySelector('.cross-worlds-nav');
                const footer = document.querySelector('.about-footer');
                return JSON.stringify({
                    docHeight: document.documentElement.scrollHeight,
                    vh: window.innerHeight,
                    vw: window.innerWidth,
                    maxScroll: document.documentElement.scrollHeight - window.innerHeight,
                    strengths: { top: strengths ? strengths.offsetTop : 0, height: strengths ? strengths.offsetHeight : 0 },
                    grid: { top: grid ? grid.offsetTop : 0, height: grid ? grid.offsetHeight : 0 },
                    cross: { top: cross ? cross.offsetTop : null, height: cross ? cross.offsetHeight : null },
                    footer: { top: footer ? footer.offsetTop : null, height: footer ? footer.offsetHeight : null }
                });
            })()"""
        })
        print("Page layout details:", res.get("result", {}).get("value"))
    finally:
        proc.terminate()

if __name__ == "__main__":
    main()
