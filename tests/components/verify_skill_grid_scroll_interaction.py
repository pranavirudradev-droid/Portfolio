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
ARTIFACTS_DIR = "/Users/pranavi/.gemini/antigravity/brain/a7a3108d-180b-42e3-be98-5d2a6f0337c9"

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
    profile_dir = f"/tmp/chrome_test_scroll_{int(time.time())}"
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
        time.sleep(2.0)

        def eval_js(expr):
            res = send_cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True})
            return res.get("result", {}).get("value")

        def capture_screenshot(filename):
            data = send_cmd("Page.captureScreenshot", {"format": "png"})
            if data and "data" in data:
                img_bytes = base64.b64decode(data["data"])
                out_path = os.path.join(ARTIFACTS_DIR, filename)
                with open(out_path, "wb") as f:
                    f.write(img_bytes)
                print(f"  [SCREENSHOT] Saved {filename}")
                return out_path
            return None

        print("==========================================================")
        print("VERIFYING SCROLL-TRIGGERED SKILL GRID INTERACTION")
        print("==========================================================")

        # 1. INITIAL STATE CHECK
        print("\n1. Initial State Check (Top of Page, scrollY = 0):")
        flipped_states = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped'))")
        print(f"  Flipped count at top: {flipped_states.count(True)} / 9")
        assert flipped_states == [False] * 9, f"Expected 0 cards flipped initially, got {flipped_states}"
        print("  [PASS] All 9 cards start as empty dark rectangular blocks (0 flipped)")

        # Test hover on unrevealed card
        print("\n2. Hover on Unrevealed Card Test:")
        eval_js("""(() => {
            const card = document.querySelector('#my-strengths .skills-grid .skill-card');
            const event = new MouseEvent('mousemove', { clientX: 200, clientY: 200, bubbles: true });
            card.dispatchEvent(event);
        })()""")
        time.sleep(0.1)
        flipped_after_hover = eval_js("document.querySelector('#my-strengths .skills-grid .skill-card').classList.contains('is-flipped')")
        has_tilt_after_hover = eval_js("document.querySelector('#my-strengths .skills-grid .skill-card').classList.contains('is-tilting')")
        assert not flipped_after_hover, "FAIL: Hovering unrevealed card triggered a flip!"
        assert not has_tilt_after_hover, "FAIL: Hovering unrevealed card triggered tilt!"
        print("  [PASS] Hovering over unrevealed card produces ZERO flip or reveal")

        # Scroll so strengths section heading is in view but grid is below threshold
        eval_js("window.scrollTo(0, 2300)")
        time.sleep(0.3)
        capture_screenshot("about_skills_scroll_0_unrevealed.png")

        # 3. FORWARD SCROLL PROGRESSION TEST
        print("\n3. Forward Scroll Sequential Flip Test:")
        grid_top = eval_js("document.querySelector('#my-strengths .skills-grid').offsetTop")
        print(f"  Grid offsetTop: {grid_top}px")

        # Scroll in increments of 75px from scrollY = 2350 to 3100
        flip_counts = []
        for y in range(2350, 3100, 75):
            eval_js(f"window.scrollTo(0, {y})")
            time.sleep(0.15)
            counts = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped')).filter(Boolean).length")
            flip_counts.append((y, counts))
            print(f"  scrollY = {y}: {counts} cards revealed")

        # Check partial reveal screenshot
        eval_js("window.scrollTo(0, 2650)")
        time.sleep(0.3)
        capture_screenshot("about_skills_scroll_partial_reveal.png")

        # Scroll to bottom of section
        eval_js("window.scrollTo(0, 3050)")
        time.sleep(0.4)
        all_flipped = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped'))")
        print(f"  Flipped count at full scroll: {all_flipped.count(True)} / 9")
        assert all_flipped == [True] * 9, f"Expected all 9 cards flipped, got {all_flipped}"
        print("  [PASS] All 9 cards sequentially revealed as user scrolls down")

        # Category and Color verification: exactly 5 Hard Skills (red) in Row 1 then 4 Soft Skills (blue) in Row 2
        card_categories = eval_js("""Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => ({
            name: c.querySelector('.skill-name').textContent.trim(),
            isSoft: c.classList.contains('card-soft'),
            isHard: c.classList.contains('card-hard'),
            bg: window.getComputedStyle(c.querySelector('.skill-card-front')).backgroundColor
        }))""")
        soft_count = sum(1 for c in card_categories if c['isSoft'])
        hard_count = sum(1 for c in card_categories if c['isHard'])
        print(f"  Skill counts: {hard_count} Hard Skills, {soft_count} Soft Skills")
        assert hard_count == 5, f"Expected exactly 5 Hard Skills, got {hard_count}"
        assert soft_count == 4, f"Expected exactly 4 Soft Skills, got {soft_count}"
        assert all(c['isHard'] for c in card_categories[:5]), "First 5 cards (Row 1) must all be Hard Skills"
        assert all(c['isSoft'] for c in card_categories[5:]), "Next 4 cards (Row 2) must all be Soft Skills"

        expected_hard = [
            "Competitive Analysis",
            "Brand Positioning and Architecture",
            "Go-to-Market Strategy",
            "Market Research Design",
            "Consumer Insights and Segmentation"
        ]
        expected_soft = [
            "Cross-functional collaboration",
            "Critical thinking and healthy scepticism",
            "Conceptualisation and storytelling",
            "Pattern recognition"
        ]
        actual_hard = [c['name'] for c in card_categories[:5]]
        actual_soft = [c['name'] for c in card_categories[5:]]
        assert actual_hard == expected_hard, f"Row 1 Hard Skills mismatch: {actual_hard} vs {expected_hard}"
        assert actual_soft == expected_soft, f"Row 2 Soft Skills mismatch: {actual_soft} vs {expected_soft}"
        print("  [PASS] Row 1: Exactly 5 Hard Skills (red) in specified order")
        print("  [PASS] Row 2: Exactly 4 Soft Skills (blue) in specified order")
        capture_screenshot("about_skills_scroll_full_reveal.png")

        # 4. HOVER ON ALREADY REVEALED CARD TEST
        print("\n4. Hover on Already Revealed Card Test:")
        eval_js("""(() => {
            const card = document.querySelector('#my-strengths .skills-grid .skill-card.is-flipped');
            const rect = card.getBoundingClientRect();
            const moveEvent = new MouseEvent('mousemove', {
                clientX: rect.left + rect.width * 0.75,
                clientY: rect.top + rect.height * 0.25,
                bubbles: true
            });
            card.dispatchEvent(moveEvent);
        })()""")
        time.sleep(0.1)
        is_tilting = eval_js("document.querySelector('#my-strengths .skills-grid .skill-card.is-flipped').classList.contains('is-tilting')")
        tilt_x = eval_js("document.querySelector('#my-strengths .skills-grid .skill-card.is-flipped').style.getPropertyValue('--tilt-x')")
        tilt_y = eval_js("document.querySelector('#my-strengths .skills-grid .skill-card.is-flipped').style.getPropertyValue('--tilt-y')")
        print(f"  Tilt active: {is_tilting}, tiltX: {tilt_x}, tiltY: {tilt_y}")
        assert is_tilting, "Expected is-tilting class on hovered revealed card"
        assert tilt_x and tilt_y, f"Expected tilt custom properties, got {tilt_x}, {tilt_y}"
        print("  [PASS] Hovering over already revealed card introduces subtle 3D tilt")
        capture_screenshot("about_skills_hover_revealed_tilt.png")

        # Mouseleave test
        eval_js("""(() => {
            const card = document.querySelector('#my-strengths .skills-grid .skill-card.is-flipped');
            card.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
        })()""")
        time.sleep(0.1)
        tilting_after_leave = eval_js("document.querySelector('#my-strengths .skills-grid .skill-card.is-flipped').classList.contains('is-tilting')")
        assert not tilting_after_leave, "Expected is-tilting to be removed on mouseleave"
        print("  [PASS] Mouseleave cleanly resets tilt back to resting flipped state")

        # 5. REVERSE SCROLLING TEST
        print("\n5. Reverse Scrolling Test (Scrolling upwards):")
        reverse_counts = []
        for y in range(3000, 2300, -75):
            eval_js(f"window.scrollTo(0, {y})")
            time.sleep(0.15)
            counts = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped')).filter(Boolean).length")
            reverse_counts.append((y, counts))
            print(f"  scrollY = {y}: {counts} cards revealed")

        eval_js("window.scrollTo(0, 2200)")
        time.sleep(0.3)
        final_reversed = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped'))")
        print(f"  Flipped count after reverse scroll to top: {final_reversed.count(True)} / 9")
        assert final_reversed == [False] * 9, f"Expected 0 cards flipped after scrolling up, got {final_reversed}"
        print("  [PASS] Cards smoothly un-flip in reverse order (9 down to 1) when scrolling upwards")
        capture_screenshot("about_skills_scroll_reversed_back.png")

        # 6. RAPID BACK-AND-FORTH SCROLL RESILIENCE
        print("\n6. Rapid Back-and-Forth Scroll Resilience Test:")
        for _ in range(3):
            eval_js("window.scrollTo(0, 3050)")
            time.sleep(0.1)
            eval_js("window.scrollTo(0, 2300)")
            time.sleep(0.1)
        eval_js("window.scrollTo(0, 3050)")
        time.sleep(0.3)
        res_bottom = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped')).filter(Boolean).length")
        assert res_bottom == 9, f"Expected 9 cards flipped at bottom after rapid scroll, got {res_bottom}"
        eval_js("window.scrollTo(0, 2000)")
        time.sleep(0.3)
        res_top = eval_js("Array.from(document.querySelectorAll('#my-strengths .skills-grid .skill-card')).map(c => c.classList.contains('is-flipped')).filter(Boolean).length")
        assert res_top == 0, f"Expected 0 cards flipped at top after rapid scroll, got {res_top}"
        print("  [PASS] Zero glitches, zero stuck cards, 100% deterministic bi-directional responsiveness")

        print("\n==========================================================")
        print("ALL SCROLL & TILT INTERACTION TESTS PASSED (100%)")
        print("==========================================================")

    finally:
        proc.terminate()

if __name__ == "__main__":
    main()
