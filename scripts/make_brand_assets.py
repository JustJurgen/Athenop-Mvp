#!/usr/bin/env python3
"""Regenerate the derived brand files from the logo in frontend/assets/branding/.

    python scripts/make_brand_assets.py

Replace `frontend/assets/branding/logo.png|jpg|jpeg|webp` with your own file and run this
again: the app icon, the app splash screen, the website favicons, the web loader (the first
screen a browser shows) and the install icons follow, without any code change. The logo is
used as a square tile; a non-square picture is padded with the colour of its top-left pixel.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "frontend" / "assets"
BRANDING = ASSETS / "branding"
LOGO_ORDER = ("logo.png", "logo.webp", "logo.jpg", "logo.jpeg")
PRODUCT = "AthenOp"
DESCRIPTION = "AthenOp - patient-controlled permission for health documents. Demo with fictional data."
BRAND_NAVY = "#10243A"  # the brand colour behind the loader, the same as the app's own start screen

LOADER = """<div id="athenop-loader" role="status" aria-label="Loading">
    <style>
      html, body { background: __NAVY__; margin: 0; height: 100%; }

      #athenop-loader {
        position: fixed;
        inset: 0;
        z-index: 9999;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 18px;
        background: __NAVY__;
        color: #FFFFFF;
        font-family: Inter, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      }

      #athenop-loader img {
        width: 104px;
        height: 104px;
        border-radius: 26px;
        box-shadow: 0 18px 40px rgba(0, 0, 0, .28);
      }

      #athenop-loader .name {
        font-size: 30px;
        font-weight: 700;
        letter-spacing: -.02em;
      }

      #athenop-loader .bar {
        width: 120px;
        height: 4px;
        border-radius: 2px;
        background: rgba(142, 231, 198, .22);
        overflow: hidden;
      }

      #athenop-loader .bar::after {
        content: "";
        display: block;
        width: 40%;
        height: 100%;
        border-radius: 2px;
        background: #8EE7C6;
        animation: athenop-loading 1.1s ease-in-out infinite;
      }

      @keyframes athenop-loading {
        0% { transform: translateX(-100%); }
        100% { transform: translateX(250%); }
      }
    </style>
    <img src="icons/icon-192.png" alt="" />
    <div class="name">__NAME__</div>
    <div class="bar"></div>
  </div>
  <script>
    // Between the Flutter engine's first frame and the app's start screen the Flet client shows a plain
    // "Working..." screen for a moment. This loader has its own id (the Flet client removes #athenop-loader at
    // its first frame) and stays on top until the engine has drawn a frame and the app has received its
    // first data, plus a short rendering margin, so that screen is never seen. Without any signal the
    // loader gives way after eight seconds and everything works exactly as before.
    (function () {
      var loader = document.getElementById("athenop-loader");
      var shownAt = Date.now(), firstFrameAt = null, firstDataAt = null, done = false;
      function fadeOut() {
        loader.style.transition = "opacity .35s ease";
        loader.style.opacity = "0";
        setTimeout(function () { loader.remove(); }, 400);
      }
      function maybeFinish() {
        if (done || firstFrameAt === null || firstDataAt === null) return;
        done = true;
        var wait = Math.max(firstFrameAt + 450, firstDataAt + 600, shownAt + 500) - Date.now();
        setTimeout(fadeOut, Math.max(0, wait));
      }
      window.addEventListener("flutter-first-frame", function () { firstFrameAt = Date.now(); maybeFinish(); }, true);
      var Native = window.WebSocket;
      if (Native) {
        var Watched = function (url, protocols) {
          var socket = protocols === undefined ? new Native(url) : new Native(url, protocols);
          socket.addEventListener("message", function () {
            if (firstDataAt === null) { firstDataAt = Date.now(); maybeFinish(); }
          }, { once: true });
          return socket;
        };
        Watched.prototype = Native.prototype;
        Watched.CONNECTING = Native.CONNECTING;
        Watched.OPEN = Native.OPEN;
        Watched.CLOSING = Native.CLOSING;
        Watched.CLOSED = Native.CLOSED;
        window.WebSocket = Watched;
      }
      setTimeout(fadeOut, 8000);
    })();
  </script>"""


def find_logo() -> Path:
    for name in LOGO_ORDER:
        if (BRANDING / name).exists():
            return BRANDING / name
    raise SystemExit(f"No logo found in {BRANDING} (expected one of {', '.join(LOGO_ORDER)})")


def square(image: Image.Image, background: tuple[int, int, int]) -> Image.Image:
    """Pad to a square with the logo's own background colour (never crop the mark)."""
    side = max(image.size)
    canvas = Image.new("RGB", (side, side), background)
    canvas.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return canvas


def hex_colour(c) -> str:
    return "#" + "".join(f"{v:02X}" for v in c)


def flet_web_dir() -> Path | None:
    """Flet's packaged web client: the template the launcher serves, which our loader is derived from."""
    try:
        import flet_web
    except ImportError:
        return None
    return Path(flet_web.__file__).resolve().parent / "web"


def write_web_loader(navy: str) -> bool:
    """`frontend/assets/index.html` and `manifest.json` take precedence over Flet's generic ones.

    The Flet template is read from the installed package and patched, so the runtime scripts in it stay
    exactly as Flet shipped them; only the title, the description and the loading screen are ours.
    """
    web = flet_web_dir()
    if web is None or not (web / "index.html").exists():
        print("  skipped the web loader: the flet-web package is not installed in this environment")
        return False
    html = (web / "index.html").read_text(encoding="utf-8")
    html, replaced = re.subn(r'<div id="loading".*?</div>', lambda _: LOADER, html, count=1, flags=re.S)
    if not replaced:
        raise SystemExit("Flet's index.html has no loading block to replace; the template may have changed")
    html = html.replace('content="Flet application."', f'content="{DESCRIPTION}"', 1)
    html = html.replace(
        '<meta name="apple-mobile-web-app-title" content="Flet">',
        f'<meta name="apple-mobile-web-app-title" content="{PRODUCT}">',
        1,
    )
    html = html.replace("<title>Flet</title>", f"<title>{PRODUCT}</title>", 1)
    html = html.replace(
        '<link rel="manifest" href="manifest.json">',
        f'<link rel="manifest" href="manifest.json">\n  <meta name="theme-color" content="{navy}">',
        1,
    )
    html = html.replace("__NAVY__", navy).replace("__NAME__", PRODUCT)
    (ASSETS / "index.html").write_text(html, encoding="utf-8")

    manifest = {
        "name": PRODUCT,
        "short_name": PRODUCT,
        "start_url": ".",
        "display": "standalone",
        "background_color": navy,
        "theme_color": navy,
        "description": DESCRIPTION,
        "orientation": "natural",
        "prefer_related_applications": False,
        "icons": [
            {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "icons/icon-maskable-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": "icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    (ASSETS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return True


def main() -> int:
    logo_path = find_logo()
    logo = Image.open(logo_path).convert("RGB")
    corner = logo.getpixel((0, 0))
    tile = square(logo, corner)
    navy = corner

    # App icon for `flet build` (reads assets/icon.png) and the web client.
    tile.resize((1024, 1024), Image.LANCZOS).save(ASSETS / "icon.png", optimize=True)

    # Splash screen for `flet build` (reads assets/splash.png): the mark centred on its own colour.
    splash = Image.new("RGB", (1280, 1280), navy)
    mark = tile.resize((560, 560), Image.LANCZOS)
    splash.paste(mark, ((1280 - 560) // 2, (1280 - 560) // 2))
    splash.save(ASSETS / "splash.png", optimize=True)

    # Website favicons.
    tile.resize((180, 180), Image.LANCZOS).save(BRANDING / "apple-touch-icon.png", optimize=True)
    tile.resize((32, 32), Image.LANCZOS).save(BRANDING / "favicon-32.png", optimize=True)
    tile.save(BRANDING / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])

    # Web app icons (the browser tab, "Add to home screen", the install prompt) and the web loader.
    icons = ASSETS / "icons"
    icons.mkdir(exist_ok=True)
    for size in (192, 512):
        tile.resize((size, size), Image.LANCZOS).save(icons / f"icon-{size}.png", optimize=True)
        # Maskable: the system may crop to a circle or a squircle, so the mark gets a safe zone.
        padded = Image.new("RGB", (size, size), navy)
        inner = tile.resize((int(size * 0.8), int(size * 0.8)), Image.LANCZOS)
        padded.paste(inner, ((size - inner.width) // 2, (size - inner.height) // 2))
        padded.save(icons / f"icon-maskable-{size}.png", optimize=True)
    tile.resize((192, 192), Image.LANCZOS).save(icons / "apple-touch-icon-192.png", optimize=True)
    tile.resize((64, 64), Image.LANCZOS).save(ASSETS / "favicon.png", optimize=True)
    loader = write_web_loader(BRAND_NAVY)

    print(f"Logo: {logo_path.name} ({logo.width}x{logo.height}, background {hex_colour(navy)})")
    written = [
        "icon.png",
        "splash.png",
        "branding/apple-touch-icon.png",
        "branding/favicon-32.png",
        "branding/favicon.ico",
    ]
    written += [f"icons/{name}" for name in sorted(p.name for p in icons.iterdir())]
    written += ["favicon.png", "index.html", "manifest.json"] if loader else ["favicon.png"]
    for name in written:
        print(f"  wrote frontend/assets/{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
