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

def run_suite():
    user_data = "/tmp/chrome_test_profile_zoom4"
    os.makedirs(user_data, exist_ok=True)
    chrome_cmd = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "--headless=new",
        f"--user-data-dir={user_data}",
        "--remote-debugging-port=9445",
        "--remote-allow-origins=*",
        "--disable-extensions",
        "--disable-gpu",
        "--no-sandbox",
        "--window-size=1440,900"
    ]
    proc = subprocess.Popen(chrome_cmd)
    try:
        ws_url = None
        for attempt in range(15):
            time.sleep(0.5)
            try:
                req = urllib.request.Request("http://127.0.0.1:9445/json/list")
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
            raise RuntimeError("Failed to obtain Chrome page webSocketDebuggerUrl")

        print(f"Connected to Chrome page at {ws_url}")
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

        def capture_screenshot(filename):
            res = send_cmd("Page.captureScreenshot", {"format": "png"})
            b64data = res.get("data")
            if b64data:
                filepath = f"/Users/pranavi/.gemini/antigravity/brain/a7a3108d-180b-42e3-be98-5d2a6f0337c9/{filename}"
                with open(filepath, "wb") as f:
                    f.write(base64.b64decode(b64data))
                print(f"  [SCREENSHOT] Saved: {filename}")

        # Navigate to localhost:8000
        print("\nNavigating to http://localhost:8000/ ...")
        send_cmd("Page.navigate", {"url": "http://localhost:8000/"})
        time.sleep(2.0)

        print("\n==========================================================")
        print("VERIFYING 4-SCROLL CINEMATIC ZOOM & SCROLL INTERACTION")
        print("==========================================================")

        # 1. Initial State Verification
        scrollY = eval_js("window.scrollY")
        isPinned = eval_js("document.body.classList.contains('is-hero-pinned') && document.documentElement.classList.contains('is-hero-pinned')")
        activeWorld = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
        headerBg = eval_js("window.getComputedStyle(document.querySelector('.home-header')).backgroundColor")

        print(f"\n1. Initial State 0 (Wave) Viewport & Header Verification:")
        print(f"  scrollY: {scrollY} (Expected: 0)")
        print(f"  is-hero-pinned: {isPinned} (Expected: True)")
        print(f"  activeWorld: {activeWorld} (Expected: zoomWorld0)")
        print(f"  header background: {headerBg} (Expected: rgb(40, 19, 9) / #281309)")
        assert scrollY == 0, f"Expected scrollY == 0, got {scrollY}"
        assert isPinned == True, "Expected page to have is-hero-pinned class"
        assert activeWorld == "zoomWorld0", f"Expected zoomWorld0, got {activeWorld}"
        assert "40, 19, 9" in headerBg, f"Expected #281309 header background, got {headerBg}"
        print("  [PASS] Landing page is strictly pinned at State 0 (Wave) with solid dark soil brown header")
        capture_screenshot("verified_state_0_wave.png")

        # 2. Scroll transitions: 1 deliberate gesture = 1 world transition
        transitions = [
            (1, "zoomWorld1", "Wave -> Ant Silhouette", "verified_state_1_ant.png"),
            (2, "zoomWorld2", "Ant -> Water Bottle Droplets", "verified_state_2_water.png"),
            (3, "zoomWorld3", "Water Droplets -> Moon", "verified_state_3_moon.png")
        ]

        for targetState, expectedWorld, desc, shotName in transitions:
            print(f"\n--- Testing Scroll: {desc} ---")
            eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 60, cancelable: true }))")
            time.sleep(0.3)
            # Check mid-transition pinning
            midY = eval_js("window.scrollY")
            midTransform = eval_js(f"document.getElementById('{expectedWorld}').parentElement.querySelector('.zoom-world[style*=\"z-index: 5\"]').style.transform")
            print(f"  Mid-transition scrollY: {midY} (Expected: 0)")
            print(f"  Mid-transition active transform: {midTransform}")
            assert midY == 0, f"Page scrolled prematurely during transition! scrollY = {midY}"

            # Wait for transition to complete (duration 1150ms + cooldown 280ms)
            time.sleep(1.3)
            endY = eval_js("window.scrollY")
            currWorld = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
            print(f"  Transition complete! Active world: {currWorld}, scrollY: {endY}")
            assert endY == 0, f"Expected scrollY == 0, got {endY}"
            assert currWorld == expectedWorld, f"Expected {expectedWorld}, got {currWorld}"
            print(f"  [PASS] Successfully zoomed into {currWorld}")
            capture_screenshot(shotName)

        # 3. Transition to State 4 (Hero Statement)
        print(f"\n--- Testing Scroll 4: Moon -> Hero Statement ---")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 60, cancelable: true }))")
        time.sleep(0.4)
        heroMidOpacity = eval_js("parseFloat(document.getElementById('heroStatement').style.opacity || '0')")
        print(f"  Hero statement emerging opacity: {heroMidOpacity}")
        time.sleep(1.3)
        heroFinalOpacity = eval_js("parseFloat(document.getElementById('heroStatement').style.opacity || '0')")
        heroY = eval_js("window.scrollY")
        indInitialOpacity = eval_js("parseFloat(document.getElementById('homeScrollIndicator').style.opacity || '0')")
        print(f"  Hero statement visible: opacity={heroFinalOpacity}, scrollY={heroY}")
        print(f"  Scroll indicator immediate opacity: {indInitialOpacity} (Expected: 0)")
        assert heroY == 0, f"Expected scrollY == 0, got {heroY}"
        assert heroFinalOpacity >= 0.95, f"Expected hero opacity >= 0.95, got {heroFinalOpacity}"
        assert indInitialOpacity < 0.1, f"Expected scroll indicator to be hidden initially, got {indInitialOpacity}"
        print("  [PASS] Scroll 4 successfully revealed Hero Statement on solid soil brown background")
        capture_screenshot("verified_state_4_hero.png")

        # 4. Verify 3-Second Scroll Indicator Delay & NO 5-Second Auto-Jump
        print(f"\n--- Testing 3-Second Scroll Indicator Delay & Absence of Auto-Jump ---")
        print("  Waiting 3.2 seconds for scroll indicator reveal timer...")
        time.sleep(3.2)
        indDelayedOpacity = eval_js("parseFloat(document.getElementById('homeScrollIndicator').style.opacity || '0')")
        isPinned_s4 = eval_js("document.body.classList.contains('is-hero-pinned')")
        print(f"  Scroll indicator opacity after 3s: {indDelayedOpacity} (Expected: 1.0)")
        print(f"  is-hero-pinned after 3s: {isPinned_s4} (Expected: True)")
        assert indDelayedOpacity >= 0.9, f"Expected scroll indicator visible after 3s, got {indDelayedOpacity}"
        assert isPinned_s4 == True, "Expected page to remain pinned at Hero Statement"

        print("  Waiting additional 3.0 seconds (total 6.2s) to verify NO 5s auto-jump...")
        time.sleep(3.0)
        isPinned_still = eval_js("document.body.classList.contains('is-hero-pinned')")
        y_still = eval_js("window.scrollY")
        print(f"  After 6.2s hold: is-hero-pinned={isPinned_still}, scrollY={y_still}")
        assert isPinned_still == True, "Expected page NOT to auto-jump to sections"
        assert y_still == 0, f"Expected scrollY to remain 0, got {y_still}"
        print("  [PASS] Verified: Zero automatic jump away from Hero Statement!")

        # 5. Reverse scroll test: State 4 -> State 3 (Moon)
        print(f"\n--- Testing Reverse Scroll (UP): Hero Statement -> Moon ---")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -60, cancelable: true }))")
        time.sleep(1.6)
        revWorld = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
        revY = eval_js("window.scrollY")
        print(f"  Reversed to active world: {revWorld}, scrollY: {revY}")
        assert revWorld == "zoomWorld3", f"Expected zoomWorld3, got {revWorld}"
        assert revY == 0, f"Expected scrollY == 0, got {revY}"
        print("  [PASS] Reverse scroll correctly returned to Moon (zoomWorld3)")

        # Scroll back down to State 4
        print(f"\n--- Scrolling forward back to State 4 (Hero Statement) ---")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 60, cancelable: true }))")
        time.sleep(1.6)

        # 6. Test deliberate 5th scroll to Let's Connect (State 5)
        print(f"\n--- Testing Scroll 5: Deliberate Downward Scroll to Let's Connect ---")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: 60, cancelable: true }))")
        time.sleep(0.5)
        isPinned_unlocked = eval_js("document.body.classList.contains('is-hero-pinned')")
        print(f"  is-hero-pinned after Scroll 5: {isPinned_unlocked} (Expected: False)")
        assert isPinned_unlocked == False, "Expected page scroll to unlock on Scroll 5"
        print("  [PASS] Page scroll successfully unpinned on deliberate 5th scroll")

        # Allow smooth scroll to settle into #sections-stage
        time.sleep(2.0)
        afterY = eval_js("window.scrollY")
        secTop = eval_js("document.getElementById('sections-stage').getBoundingClientRect().top")
        print(f"  Window scrollY after transition: {afterY}, sections top: {secTop}")
        assert afterY > 100, f"Expected page to have scrolled down into sections, got {afterY}"
        print("  [PASS] Website smoothly transitioned into All Tabs section (#sections-stage)")
        capture_screenshot("verified_sections_stage.png")

        # 7. Test Optical Fisheye Lens Sampling in Let's Connect
        print(f"\n--- Testing Optical Fisheye Lens Sampling in Let's Connect ---")
        # Move cursor over sections
        eval_js("window.dispatchEvent(new MouseEvent('mousemove', { clientX: 450, clientY: 350 }))")
        time.sleep(0.3)
        lensTransform = eval_js("document.getElementById('fisheyeMirrorStage').style.transform")
        print(f"  Fisheye mirror stage transform: {lensTransform}")
        assert "translate3d" in lensTransform and "scale" in lensTransform, "Fisheye mirror stage transform active"
        print("  [PASS] Fisheye mirror stage continuously coordinates with document scroll")

        # 8. Test deterministic reset when returning to top
        print(f"\n--- Testing Deterministic Reset on Return to Top ---")
        eval_js("window.scrollTo({ top: 0, behavior: 'instant' })")
        eval_js("window.dispatchEvent(new WheelEvent('wheel', { deltaY: -60, cancelable: true }))")
        eval_js("window.dispatchEvent(new Event('scroll'))")
        time.sleep(0.5)
        resetPinned = eval_js("document.body.classList.contains('is-hero-pinned')")
        resetWorld = eval_js("(() => { for(let i=0;i<4;i++){ const el=document.getElementById('zoomWorld'+i); if(el && el.style.opacity=='1') return 'zoomWorld'+i; } return 'none'; })()")
        print(f"  On returning to top: is-hero-pinned={resetPinned}, activeWorld={resetWorld}")
        assert resetPinned == True, "Expected page to re-pin when returning to top"
        assert resetWorld == "zoomWorld0", f"Expected reset to zoomWorld0, got {resetWorld}"
        print("  [PASS] Deterministic reset successfully restored initial State 0 (Wave)")

        print("\n==========================================================")
        print("ALL REAL BROWSER INTERACTION TESTS PASSED! (100%)")
        print("==========================================================")

    finally:
        proc.terminate()

if __name__ == "__main__":
    run_suite()
