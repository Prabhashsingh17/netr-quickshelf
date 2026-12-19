"""Test responsive UI on a private loopback server using the bundled snapshot."""
from pathlib import Path
import os, socket, tempfile, threading, time, sqlite3
import uvicorn
from playwright.sync_api import sync_playwright, expect

def check(browser, url, width, height):
    p = browser.new_page(viewport=dict(width=width, height=height), reduced_motion="reduce")
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda msg: errors.append((msg.text,msg.location)) if msg.type=="error" else None)
    p.on("response", lambda r: errors.append(r.status) if r.status>=400 else None)
    p.set_default_timeout(8000)
    def fits():
        overflow = p.evaluate("document.documentElement.scrollWidth - innerWidth")
        if overflow > 0:
            raise RuntimeError(f"{width}px: horizontal overflow {overflow}px")
    def update(action):
        with p.expect_response(lambda r: r.url.startswith(url+"/api")) as event:
            action()
        event.value.body()
        p.wait_for_load_state("networkidle")
    try:
        p.goto(url, wait_until="networkidle")
        if not p.evaluate("async () => (await document.fonts.load('16px Inter')).length > 0"): raise RuntimeError("Inter failed to load")
        metrics=p.locator("#metrics")
        expect(metrics).to_contain_text("34.95%")
        expect(p.locator("#trend-chart svg").first).to_be_visible()
        fits()
        update(lambda:p.select_option("#keyword-filter","protein bar"))
        expect(metrics).to_contain_text("35.71%")
        update(lambda:p.select_option("#city-filter",index=1))
        update(lambda:p.select_option("#store-filter",index=1))
        update(lambda:p.click("#reset-filters"))
        expect(metrics).to_contain_text("34.95%")
        update(lambda:p.click("#refresh"))
        sort=p.locator('[data-sort="keyword"]')
        sort.click()
        direction=sort.locator("..").get_attribute("aria-sort")
        sort.click()
        expect(sort.locator("..")).to_have_attribute("aria-sort","descending" if direction=="ascending" else "ascending")
        p.locator(".suggestion").first.click()
        expect(p.locator("#assistant-mode")).to_have_text("Offline keyword mode")
        expect(p.locator(".assistant-message").last).to_contain_text("35.71%")
        p.locator(".evidence-details summary").last.click()
        expect(p.locator(".evidence-details pre").last).to_be_visible()
        fits()
        if errors:
            raise RuntimeError(str(errors))
        print(f"PASS {width}x{height}: chart, filters, reset, refresh, sort, answer, evidence, no page overflow or browser errors",flush=True)
    finally:
        p.close()

def main():
    root=Path(__file__).resolve().parent
    os.chdir(root)
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        os.environ.update(GEMINI_API_KEY="", OPENAI_API_KEY="", SHELF_DB=str(Path(tmp)/"test.db"))
        src=sqlite3.connect((root/"shelf.db").as_uri()+"?mode=ro",uri=True)
        dst=sqlite3.connect(os.environ["SHELF_DB"])
        src.backup(dst)
        dst.close()
        src.close()
        sock.bind(("127.0.0.1",0))
        url="http://127.0.0.1:"+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config("app:app",log_level="error"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            if not server.started: raise RuntimeError("Test server could not start")
            with sync_playwright() as pw:
                b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
                print("Chromium",b.version)
                for size in [(320,640),(390,844),(768,1024),(1366,768),(1440,900)]:
                    check(b,url,*size)
                b.close()
        finally:
            server.should_exit=True
            thread.join(5)
if __name__=="__main__":
    main()
