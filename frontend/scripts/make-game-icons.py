"""Makes the drawn icons (web/icons.js) for Minecraft's own server list: 64x64 pictures in dashboard/game_icons.

Only needed after a change in web/icons.js:  uvx --with playwright python frontend/scripts/make-game-icons.py
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parents[2]
STYLE = """
  body { margin: 0; background: transparent }
  div { width: 64px; height: 64px; border-radius: 14px; background: #17201a; display: grid; place-items: center }
  svg { fill: none; stroke: #5ff56a; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round }
"""

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 64, "height": 64})
    page.set_content(f"<style>{STYLE}</style><div></div>")
    page.add_script_tag(path=ROOT / "web/icons.js")
    for name in page.evaluate("serverIcons"):
        page.evaluate("name => document.querySelector('div').innerHTML = serverIcon(name, 46)", name)
        page.screenshot(path=ROOT / f"dashboard/game_icons/{name or 'cube'}.png", omit_background=True)
    browser.close()
