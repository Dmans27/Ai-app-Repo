"""The LocalLane map in a real (headless) browser: tap a pin -> half card -> full listing -> close.

Optional: skipped unless Playwright is installed. To turn it on once:
    pip install playwright && python -m playwright install chromium
The map style and tiles can't load with the fake Mapbox token, so the map is blank;
the pins and the cards are what's checked.
"""
import os
import threading

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

PHONE = {"width": 390, "height": 844}
_NO_GL = []
STATE = """() => { const d = document.getElementById('detail');
  return {cls: d.className, hidden: d.hidden, top: Math.round(d.getBoundingClientRect().top),
          x: getComputedStyle(document.getElementById('detail-x')).display,
          xTop: Math.round(document.getElementById('detail-x').getBoundingClientRect().top),
          bar: getComputedStyle(document.querySelector('.detail__bar')).display}; }"""


@pytest.fixture(scope="module")
def server(app):
    from werkzeug.serving import make_server
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"Chromium isn't installed for Playwright ({exc.__class__.__name__}): python -m playwright install chromium")
        yield b
        b.close()


@pytest.fixture()
def page(browser, server):
    pg = browser.new_page(viewport=PHONE, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    local_gl = os.environ.get("MAPBOX_GL_DIR")   # a folder with mapbox-gl.js/.css, for machines that can't reach api.mapbox.com

    def route(r):
        url = r.request.url
        if local_gl and url.endswith(("mapbox-gl.js", "mapbox-gl.css")):
            name = url.rsplit("/", 1)[-1]
            r.fulfill(path=os.path.join(local_gl, name), content_type="application/javascript" if name.endswith(".js") else "text/css")
        elif url.startswith(server) or "mapbox-gl" in url or "fonts.g" in url:
            r.continue_()
        else:
            r.abort()        # tiles, photos, analytics: not needed
    pg.route("**/*", route)
    # mode=story&safe=47: as in the app, under an iPhone status bar 47px tall
    pg.goto(server + "/embed/route-map?s=mo-doner,anatolia,kebap-haus&style=mansfield&mode=story&safe=47",
            wait_until="domcontentloaded")
    try:
        if _NO_GL:
            raise RuntimeError
        pg.wait_for_function("typeof mapboxgl !== 'undefined'", timeout=15000)
    except Exception:  # noqa: BLE001
        _NO_GL.append(True)      # don't wait again for the next test
        pg.close()
        pytest.skip("Mapbox GL JS couldn't load (offline?): set MAPBOX_GL_DIR to a folder with mapbox-gl.js and mapbox-gl.css")
    pg.wait_for_function("document.querySelectorAll('.mapboxgl-marker').length >= 3", timeout=15000)
    pg.errors = errors
    yield pg
    pg.close()


def test_pin_opens_a_half_card(page):
    page.locator(".mapboxgl-marker").first.click(force=True)
    page.wait_for_timeout(900)
    s = page.evaluate(STATE)
    assert "is-half" in s["cls"] and not s["hidden"]
    assert PHONE["height"] * 0.4 < s["top"] < PHONE["height"] * 0.55     # the bottom half, map above it
    assert s["bar"] == "none"                                             # no bar on the half card
    assert s["x"] == "flex"                                               # the round close button


def test_full_listing_then_back_then_close(page):
    page.locator(".mapboxgl-marker").first.click(force=True)
    page.wait_for_timeout(900)
    page.evaluate("document.getElementById('detail-scroll').scrollTop = 30")   # scrolling the card opens the whole listing
    page.wait_for_timeout(700)
    s = page.evaluate(STATE)
    assert "is-half" not in s["cls"] and s["top"] == 0
    assert s["xTop"] >= 47                                                # close button below the status bar, not under the clock
    page.click("#detail-grab")                                            # the pull bar: back to half
    page.wait_for_timeout(500)
    assert "is-half" in page.evaluate(STATE)["cls"]
    page.click("#detail-x")
    page.wait_for_timeout(600)
    assert page.evaluate(STATE)["hidden"]


def test_no_script_errors(page):
    page.locator(".mapboxgl-marker").first.click(force=True)
    page.wait_for_timeout(600)
    # the fake token makes Mapbox fail to load its style; anything else is ours
    ours = [e for e in page.errors if "mapbox" not in e.lower() and "Failed to fetch" not in e]
    assert ours == []
