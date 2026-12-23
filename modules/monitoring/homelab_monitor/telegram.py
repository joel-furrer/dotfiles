"""Private, fixed Telegram status pages and bounded incident notifications."""

import json
import logging
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from .metrics import collect, conditions, panels

PAGES = {
    "start": "Homelab",
    "status": "Übersicht",
    "cpu": "CPU & Temperatur",
    "ram": "RAM & Swap",
    "disk": "Speicher",
    "uptime": "Laufzeit",
    "services": "Dienste",
    "backups": "Backups",
    "network": "Netzwerk",
    "help": "Hilfe",
}
MENU = (("status", "services"), ("cpu", "ram"), ("disk", "uptime"), ("backups", "network"), ("help",))
COOLDOWN = 6 * 3600
LOG = logging.getLogger("homelab-monitor")


def parse(update, allowed):
    callback = update.get("callback_query")
    msg = (callback or update).get("message") or {}
    sender = (callback or msg).get("from") or {}
    user = sender.get("id")
    chat = msg.get("chat") or {}
    if (
        type(user) is not int
        or user not in allowed
        or sender.get("is_bot") is not False
        or chat.get("type") != "private"
        or chat.get("id") != user
        or any(
            key in msg
            for key in (
                "message_thread_id",
                "forward_origin",
                "forward_date",
                "sender_chat",
                "business_connection_id",
                "via_bot",
                "external_reply",
                "is_topic_message",
            )
        )
    ):
        return None
    if callback:
        data = callback.get("data")
        if not isinstance(data, str) or not data.startswith("monitor:") or not msg.get("message_id"):
            return None
        page = data.removeprefix("monitor:")
    else:
        text = msg.get("text")
        if not isinstance(text, str) or not text.startswith("/"):
            return None
        page = text[1:]
    return (user, page) if page in PAGES else None


def page_content(page, data):
    if page == "start":
        body = "Nur Statusabfragen · Warnungen aktiv\nWähle eine Ansicht."
        menu = MENU
    elif page == "help":
        body = "\n".join(f"/{key} · {title}" for key, title in PAGES.items())
        body += "\n\nNur lesend. Keine Aufgaben oder Befehlsargumente."
        menu = (("start",),)
    else:
        body = panels(data)[page]
        if page == "status":
            issues = [key for key, value in conditions(data, {}).items() if value]
            if issues:
                body += "\n⚠ " + " · ".join(issues)
        menu = ((page, "start"),)
    buttons = [
        [
            {"text": "↻ Aktualisieren" if name == page else PAGES[name], "callback_data": "monitor:" + name}
            for name in row
        ]
        for row in menu
    ]
    return {"text": f"▸ {PAGES[page]}\n\n{body}", "reply_markup": {"inline_keyboard": buttons}}


def notification(data, previous, now):
    current = dict(previous)
    lines = []
    for key, problem in conditions(data, previous).items():
        if problem is None:
            continue
        if problem and (key not in previous or now - previous[key] >= COOLDOWN):
            detail = ""
            if key == "Speicherplatz":
                detail = f" · {data['disk']:.1f} % belegt"
            elif key.startswith("Temperatur "):
                detail = f" · {data['temp'][key.split()[1]]:.0f} °C"
            elif key.endswith("überfällig"):
                detail = " · kein Erfolg seit 36 h"
            else:
                detail = " · Dienst prüfen"
            lines.append("⚠ " + key + detail)
            current[key] = now
        elif not problem and key in previous:
            lines.append("✓ Wieder normal · " + key)
            del current[key]
    return current, "\n".join(lines)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Retry(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


def transport(token):
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))

    def call(method, **payload):
        req = urllib.request.Request(
            "https://api.telegram.org/bot" + token + "/" + method,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with opener.open(req, timeout=35) as reply:
                result = json.load(reply)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise Retry(int(json.load(error).get("parameters", {}).get("retry_after", 60))) from None
            if error.code == 400 and method in {"answerCallbackQuery", "editMessageText"}:
                # Expired callbacks and unchanged pages require no further messages.
                return None
            raise
        if not result.get("ok"):
            raise OSError("Telegram request failed")
        return result["result"]

    return call


class Monitor:
    def __init__(self, path, allowed, call):
        self.path, self.allowed, self.call = path, allowed, call
        self.state = json.loads(path.read_text()) if path.exists() else {"offset": 0, "alerts": {}}
        permitted = {str(user) for user in allowed}
        self.state["alerts"] = {key: value for key, value in self.state["alerts"].items() if key in permitted}
        self.last = {}
        self.save()

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state))
        tmp.chmod(0o600)
        tmp.replace(self.path)

    def handle(self, update):
        if update["update_id"] < self.state["offset"]:
            return
        self.state["offset"] = update["update_id"] + 1
        request = parse(update, self.allowed)
        if not request:
            return
        user, page = request
        LOG.info("Authorized status view: %s", page)
        self.state["alerts"].setdefault(str(user), {})
        callback = update.get("callback_query")
        if callback:
            self.call("answerCallbackQuery", callback_query_id=callback["id"])
        now = time.monotonic()
        time.sleep(max(0, 1.05 - (now - self.last.get(user, -10))))
        self.last[user] = time.monotonic()
        content = page_content(page, None if page in {"start", "help"} else collect())
        if callback:
            self.call(
                "editMessageText", chat_id=user, message_id=callback["message"]["message_id"], **content
            )
        else:
            self.call("sendMessage", chat_id=user, protect_content=True, **content)

    def alert(self, data, now):
        for user, previous in self.state["alerts"].items():
            current, body = notification(data, previous, now)
            if body:
                try:
                    self.call(
                        "sendMessage",
                        chat_id=int(user),
                        protect_content=True,
                        text="Homelab\n" + body + "\n\n/status",
                    )
                except urllib.error.HTTPError as error:
                    if error.code != 403:
                        raise
                    LOG.warning("Delivery blocked by recipient")
                    continue
                LOG.info("Incident notification delivered")
                self.state["alerts"][user] = current
                self.save()

    def run(self):
        delay, next_check = 1, 0
        while True:
            try:
                if time.monotonic() >= next_check:
                    self.alert(collect(), int(time.time()))
                    next_check = time.monotonic() + 60
                batch = self.call(
                    "getUpdates",
                    offset=self.state["offset"],
                    timeout=20,
                    allowed_updates=["message", "callback_query"],
                    limit=25,
                )
                for update in batch:
                    self.handle(update)
                if batch:
                    self.save()
                delay = 1
            except (OSError, ValueError, Retry) as error:
                LOG.warning("Monitoring request unavailable (%s)", type(error).__name__)
                time.sleep(max(delay, error.seconds if isinstance(error, Retry) else 0))
                delay = min(60, delay * 2)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    users = json.loads((credentials / "users").read_text())
    if not isinstance(users, list) or not users or not all(type(i) is int and i > 0 for i in users):
        raise SystemExit("Invalid user allowlist")
    token = (credentials / "token").read_text().strip()
    if not token:
        raise SystemExit("Missing bot token")
    monitor = Monitor(Path(os.environ["STATE_DIRECTORY"]) / "state.json", set(users), transport(token))
    LOG.info("Read-only monitor started")
    monitor.run()
