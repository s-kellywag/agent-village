"""Notification adapters. The village ships an interface and two local sinks only.

  console  prints to stdout (default)
  file     appends one JSON line per message to a file
Anything that leaves the machine (email, chat webhooks, phone push) is yours to add: subclass
Notifier and register it. Nothing in this repository sends a message anywhere.
"""
import json
import sys

from .config import resolve


class Notifier:
    def send(self, subject, body):  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleNotifier(Notifier):
    def __init__(self, stream=None):
        self.stream = stream or sys.stdout

    def send(self, subject, body):
        print(f"[notify] {subject}\n{body}", file=self.stream)


class FileNotifier(Notifier):
    def __init__(self, path):
        self.path = path

    def send(self, subject, body):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"subject": subject, "body": body}) + "\n")


class NoneNotifier(Notifier):
    def send(self, subject, body):
        pass


def from_config(config):
    n = config.notify or {}
    kind = n.get("adapter", "console")
    if kind == "console":
        return ConsoleNotifier()
    if kind == "file":
        return FileNotifier(resolve(config.base, n.get("path", "state/notifications.jsonl")))
    if kind == "none":
        return NoneNotifier()
    raise ValueError(f"notify.adapter '{kind}' is not built in (console, file, none); add your own Notifier")
