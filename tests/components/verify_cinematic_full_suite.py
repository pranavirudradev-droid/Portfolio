import subprocess
import time
import json
import socket
import os
import sys
import struct
import base64
from PIL import Image
import io

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT = 9452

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
    opcode = b1 & 0x0F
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

def run_suite():
    chrome_cmd = [
        CHROME_BIN,
        "--headless=new",
        f"--remote-debugging-port={PORT}",
        "--no-sandbox",
        "--window-size=1440,900"
    ]
    proc = subprocess.Popen(chrome_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        import urllib.request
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

        def wait_for_idle(timeout=4.0):
            t0 = time.time()
            time.sleep(0.3)
            while time.time() - t0 < timeout:
                is_trans = eval_js("window.getIsTransitioning ? window.getIsTransitioning() : false")
                is_cool = eval_js("window.getIsCooldown ? window.getIsCooldown() : false")
                if not is_trans and not is_cool:
                    return
                time.sleep(0.05)

        send_cmd("Page.navigate", {"url": "http://localhost:8000/"})
        time.sleep(2.0)

        print("\n" + "="*60)
        print("MASTER VERIFICATION SUITE: CINEMATIC LANDING PAGE")
        print("="*60)

        # 1. Check Initial State on Load
        print("\n[Priority 1 & 2] Testing Initial State & Immediate First Scroll...")
        pinned = eval_js("document.documentElement.classList.contains('is-hero-pinned') && document.body.classList.contains('is-hero-pinned')")
        assert pinned, "Landing page must be statically pinned on load"
        st = eval_js("window.getCurrentState()")
        p = eval_js("window.getCurrentP()")
        assert st == 0 and p == 0.0, f"Expected State 0 (Wave) on load, got state {st}, P {p}"
        print("  ✓ Statically pinned, initial state = 0 (Wave)")

        # First scroll down
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 25, cancelable: true }))")
        time.sleep(0.1)
        transitioning = eval_js("window.getCurrentP() > 0.0")
        assert transitioning, "First scroll must immediately trigger transition"
        print("  ✓ First scroll immediately responsive on single gesture")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        p = eval_js("window.getCurrentP()")
        assert st == 1 and p == 1.0, f"Expected State 1 (Ant), got state {st}, P {p}"
        print("  ✓ Transitioned 0 -> 1 (Wave -> Ant) successfully")

        # Second scroll down (Ant -> Water)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 2, f"Expected State 2 (Water), got state {st}"
        print("  ✓ Transitioned 1 -> 2 (Ant -> Water Droplets) successfully")

        # Third scroll down (Water -> Moon)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 3, f"Expected State 3 (Moon), got state {st}"
        print("  ✓ Transitioned 2 -> 3 (Water Droplets -> Moon) successfully")

        # Fourth scroll down (Moon -> Hero)
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 4, f"Expected State 4 (Hero Statement), got state {st}"
        hero_visible = eval_js("document.getElementById('heroStatement').classList.contains('is-visible')")
        assert hero_visible, "Hero statement must be visible in State 4"
        print("  ✓ Transitioned 3 -> 4 (Moon -> Hero Statement) successfully")

        # Test Hero Hold & Indicator
        print("\n[Priority 4 & 5] Testing Hero Statement Hold & Scroll Indicator...")
        ind_init = eval_js("document.getElementById('homeScrollIndicator').style.opacity")
        assert ind_init == "0", f"Scroll indicator must remain hidden during 3s hold, got opacity {ind_init}"
        print("  ✓ Scroll indicator initially hidden during 3-second hold")
        time.sleep(3.2)
        ind_shown = eval_js("document.getElementById('homeScrollIndicator').style.opacity")
        assert ind_shown == "1", f"Scroll indicator must be visible after 3s hold, got opacity {ind_shown}"
        print("  ✓ Scroll indicator revealed after 3-second hold")

        # 5th Scroll into Sections & Reset on Return
        print("\n[Priority 5] Testing 5th Scroll to Sections & Deterministic Reset...")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 30, cancelable: true }))")
        time.sleep(1.0)
        unpinned = eval_js("!document.documentElement.classList.contains('is-hero-pinned')")
        assert unpinned, "5th scroll from Hero must unlock page scroll to sections"
        print("  ✓ 5th scroll unlocked page scroll and initiated transition to sections")

        # Simulate returning to top from sections
        eval_js("window.scrollTo(0, 0)")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -25, cancelable: true }))")
        time.sleep(0.5)
        repinned = eval_js("document.documentElement.classList.contains('is-hero-pinned')")
        reset_st = eval_js("window.getCurrentState()")
        assert repinned, "Returning to top must re-pin landing page"
        assert reset_st == 0, f"Returning to top must reset to State 0 (Wave), got {reset_st}"
        print("  ✓ Scrolling back to top deterministically re-pins and resets to State 0 (Wave)")

        # Now test full photographic sequence again to State 4 and test Reverse Scrolling
        print("\n[Priority 3] Advancing to State 4 to test Reverse Scrolling Trajectory...")
        for target in range(1, 5):
            eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 25, cancelable: true }))")
            wait_for_idle()
            st = eval_js("window.getCurrentState()")
            assert st == target, f"Expected State {target}, got {st}"
        print("  ✓ Re-reached State 4 (Hero Statement)")

        # Test Reverse Scrolling (4 -> 3 -> 2 -> 1 -> 0)
        print("\n[Priority 3] Testing Reverse Camera Trajectory (4 -> 3 -> 2 -> 1 -> 0)...")
        # Hero -> Moon
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 3, f"Expected reversed to State 3 (Moon), got state {st}"
        print("  ✓ Reversed 4 -> 3 (Hero -> Moon) smoothly")

        # Moon -> Water
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 2, f"Expected reversed to State 2 (Water), got state {st}"
        print("  ✓ Reversed 3 -> 2 (Moon -> Water) smoothly")

        # Water -> Ant
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 1, f"Expected reversed to State 1 (Ant), got state {st}"
        print("  ✓ Reversed 2 -> 1 (Water -> Ant) smoothly")

        # Ant -> Wave
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -25, cancelable: true }))")
        wait_for_idle()
        st = eval_js("window.getCurrentState()")
        assert st == 0, f"Expected reversed to State 0 (Wave), got state {st}"
        print("  ✓ Reversed 1 -> 0 (Ant -> Wave) smoothly")

        # Test Mid-Transition Reversal
        print("\n[Priority 3] Testing Mid-Flight Direction Reversal...")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 30, cancelable: true }))")
        time.sleep(0.5)
        mid_p = eval_js("window.getCurrentP()")
        print(f"  Mid-flight forward P = {mid_p:.2f}")
        assert 0.1 < mid_p < 0.9, f"Expected mid-flight progress, got {mid_p}"
        # Reverse mid-flight
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -40, cancelable: true }))")
        time.sleep(1.4)
        final_st = eval_js("window.getCurrentState()")
        assert final_st == 0, f"Expected mid-flight reversal back to State 0, got state {final_st}"
        print("  ✓ Mid-flight reversal curved back to State 0 with continuous physics")

        print("\n" + "="*60)
        print("ALL MASTER IMPLEMENTATION TESTS PASSED (100%)!")
        print("="*60)

    finally:
        proc.terminate()

if __name__ == "__main__":
    run_suite()
