r"""Parsely link fetcher for the Parse Compare tab (optional network helper).

Uses Scrapling's StealthySession (headless Chromium with Cloudflare solving) because parsely.io
sits behind a Cloudflare managed challenge.  Requires the optional packages
`scrapling[fetchers]` in the lab venv.  Credentials and the persistent browser profile live in
%LOCALAPPDATA%\hermes\swtor-lab\parsely\ (never inside the repo):

    creds.json   {"username": "...", "password": "..."}   (written when the user saves them in the tab)
    profile/     browser profile (Cloudflare clearance + login cookies persist between runs)

Members-only parse pages need a logged-in account; anonymous fetches only return the login page.
"""

import json
import os
from pathlib import Path

BASE = "https://parsely.io"
CONFIG_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "hermes" / "swtor-lab" / "parsely"
CREDS_FILE = CONFIG_DIR / "creds.json"
PROFILE_DIR = CONFIG_DIR / "profile"


def load_creds():
    try:
        data = json.loads(CREDS_FILE.read_text(encoding="utf-8"))
        if data.get("username") and data.get("password"):
            return data["username"], data["password"]
    except Exception:
        pass
    return None


def save_creds(username, password):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CREDS_FILE.write_text(json.dumps({"username": username, "password": password}, indent=2),
                          encoding="utf-8")
    return CREDS_FILE


def normalize_url(url):
    """Accepts a full parsely.io URL or a /parser/view/... path; returns the absolute URL."""
    u = str(url or "").strip()
    if not u:
        raise ValueError("Paste a Parsely parse link first (https://parsely.io/parser/view/<log>/<entry>/<pov>).")
    if u.startswith("/"):
        u = BASE + u
    if not u.startswith("http"):
        u = "https://" + u
    if "/parser/view/" not in u:
        raise ValueError("That is not a Parsely parse view link (/parser/view/<log>/<entry>/<pov>).")
    return u.split("#", 1)[0]


def _login_action(page, username, password):
    page.wait_for_selector("#site-login-panel", state="attached", timeout=25000)
    page.eval_on_selector("#site-login-username", "(el, v) => { el.value = v; }", username)
    page.eval_on_selector("#site-login-password", "(el, v) => { el.value = v; }", password)
    page.eval_on_selector("#site-login-panel", "f => f.submit()")
    try:
        page.wait_for_load_state("networkidle", timeout=30000)
    except Exception:
        pass
    page.wait_for_timeout(2000)


def fetch_parse_html(url, creds=None, on_status=None):
    """Fetches a Parsely parse-view page (solves Cloudflare + logs in) and returns the HTML text."""
    try:
        from scrapling.fetchers import StealthySession
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("scrapling is not installed in the lab venv "
                           "(uv pip install 'scrapling[fetchers]'): %s" % exc)

    def say(msg):
        if on_status:
            try:
                on_status(msg)
            except Exception:
                pass

    target = normalize_url(url)
    creds = creds or load_creds()
    if not creds:
        raise RuntimeError("No Parsely credentials saved: enter username/password when prompted.")
    username, password = creds
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    say("Opening stealth browser session (Cloudflare)...")
    with StealthySession(headless=True, solve_cloudflare=True, timeout=90000,
                         user_data_dir=str(PROFILE_DIR)) as s:
        say("Checking Parsely login...")
        r = s.fetch(BASE + "/", network_idle=True, timeout=120000, wait=800)
        html = getattr(r, "html_content", "") or ""
        if "site-login-password" in html or "Logout" not in html:
            say("Logging in to Parsely...")
            r = s.fetch(BASE + "/", page_action=lambda page: _login_action(page, username, password),
                        network_idle=True, timeout=150000, wait=1500)
            html = getattr(r, "html_content", "") or ""
            if "site-login-password" in html:
                raise RuntimeError("Parsely login failed - check the saved username/password.")
        say("Fetching parse page...")
        resp = s.fetch(target, network_idle=True, timeout=180000, wait=1500)
        page_html = getattr(resp, "html_content", "") or ""
    if "site-login-password" in page_html:
        raise RuntimeError("Parsely returned the login page for this parse link (login expired or the link is private).")
    if 'id="logview"' not in page_html:
        raise RuntimeError("The fetched page is not a Parsely parse view (missing log view). "
                           "Use a /parser/view/<log>/<entry>/<pov> link.")
    return page_html
