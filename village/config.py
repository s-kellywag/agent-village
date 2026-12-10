"""Load and validate a village config (village.yaml or village.json).

The config is a closed schema: an unknown key is an error, named by its path, so a typo never
silently turns a feature off. Every relative path in the config is resolved against the folder
the config file lives in, so a village can be built from any working directory.
"""
import datetime
import json
import pathlib
import re

from .errors import ConfigError

ID_RE = re.compile(r"^[a-z][a-z0-9-]{1,23}$")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

KINDS = ("person", "cat", "robot")
HATS = ("none", "cap", "beret", "bow", "hard", "star", "beanie", "crown")
HAIR_STYLES = ("short", "bob", "pony", "bun")
STATIONS = ("library", "desk", "workshop", "mailbox", "noticeboard", "greenhouse", "telescope", "chest", "easel", "signpost")
SCHEDULERS = ("none", "manual", "cron", "launchd", "github-actions", "cloud-routine")
TASK_ADAPTERS = ("local", "github-issues", "notion")
NORMAL_STATUSES = ("todo", "doing", "waiting", "done", "cancelled")
MESSAGE_TYPES = ("payload", "task", "question", "handoff", "declaration")

DEFAULT_THRESHOLDS = {
    "overloadedPastDue": 3,      # this many of an agent's own open tasks past due = overloaded
    "busyWithinDays": 3,         # an agent task due within this many days (or doing) = busy
    "waitingWithinDays": 14,     # a human-owned or waiting task due within this many days = waiting
    "quietAfterDays": 7,         # nothing open and nothing finished for this long = quiet
    "overrideMaxAgeDays": 3,     # an agent's status.json override is honored for this many days
    "dataAmberAfterDays": 1,     # task data older than this shows amber on the page
    "dataRedAfterDays": 3,       # ... and red (plus a critical item) past this
    "answeredStaleAfterDays": 3, # an answered question not acted on for this long is reported as stale
    "silenceDays": 3,            # an unanswered question this old: proceed with the recommendation (reversible only)
}

DEFAULT_STATUS_MAP = {
    "todo": "todo", "to do": "todo", "open": "todo", "scheduled": "todo", "backlog": "todo",
    "doing": "doing", "in progress": "doing", "in-progress": "doing",
    "waiting": "waiting", "blocked": "waiting", "in review": "waiting", "review": "waiting",
    "done": "done", "closed": "done", "complete": "done", "completed": "done",
    "cancelled": "cancelled", "canceled": "cancelled", "wontfix": "cancelled",
}

DEFAULT_ROUTES = {
    # message type -> where it must go. "taskSource" = the human's task list; "inbox" = the target agent's inbox.
    "payload": "payloads",
    "task": "taskSource",
    "question": "questions",
    "handoff": "inbox",
    "declaration": "schedule",
}

TOP_KEYS = {
    "version", "title", "human", "timezone", "today", "thresholds", "cast", "taskSource",
    "questions", "inboxReads", "handoffs", "jobs", "redateCap", "publicDeny", "charterGlob", "agents",
    "notify", "policy", "statusOverrides", "payloads", "claims",
}
AGENT_KEYS = {
    "id", "name", "role", "publicRole", "charter", "inbox", "taskSource", "schedule", "look", "parent",
}
LOOK_KEYS = {"kind", "hair", "hairStyle", "skin", "outfit", "fur", "hat", "station", "accent"}
STATION_KEYS = {"type", "accent"}


def _load_raw(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml  # PyYAML, the one runtime dependency; only needed for YAML configs
        except ImportError as e:  # pragma: no cover - depends on the environment
            raise ConfigError([f"{path.name}: reading YAML needs PyYAML (pip install pyyaml), or use a .json config"]) from e
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ConfigError([f"{path.name}: top level must be a mapping"])
    return data


def _date(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    return datetime.date.fromisoformat(str(v)[:10])


class Agent:
    def __init__(self, raw, base):
        self.raw = raw
        self.id = raw["id"]
        self.name = raw.get("name", self.id)
        self.role = raw.get("role", "")
        self.public_role = raw.get("publicRole", "")
        self.charter = raw.get("charter")
        self.inbox = raw.get("inbox")
        self.task_source = raw.get("taskSource")
        self.schedule = raw.get("schedule") or {"adapter": "none"}
        self.look = raw.get("look") or {}
        self.parent = raw.get("parent")
        self.base = base

    def path(self, rel):
        return resolve(self.base, rel)

    @property
    def inbox_is_url(self):
        return isinstance(self.inbox, str) and re.match(r"^[a-z]+://", self.inbox) is not None


def resolve(base, rel):
    if rel is None:
        return None
    p = pathlib.Path(rel).expanduser()
    return p if p.is_absolute() else (base / p)


class Config:
    def __init__(self, path, raw):
        self.path = pathlib.Path(path).resolve()
        self.base = self.path.parent
        self.raw = raw
        self.title = raw.get("title", "Agent Village")
        self.human = raw["human"]
        self.timezone = raw.get("timezone", "UTC")
        self.pinned_today = _date(raw["today"]) if raw.get("today") else None
        th = dict(DEFAULT_THRESHOLDS)
        th.update(raw.get("thresholds") or {})
        self.thresholds = th
        self.cast = raw.get("cast") or {}
        self.task_source = raw.get("taskSource") or {"adapter": "local", "path": "tasks.yaml"}
        self.routes = dict(DEFAULT_ROUTES)   # fixed by the interface spec; not configurable
        self.redate_cap = int(raw.get("redateCap", 2))
        self.public_deny = list(raw.get("publicDeny") or [])
        self.charter_glob = raw.get("charterGlob", "agents/*/CHARTER.md")
        self.agents = [Agent(a, self.base) for a in raw.get("agents") or []]
        self.by_id = {a.id: a for a in self.agents}
        self.notify = raw.get("notify") or {"adapter": "console"}
        self.policy = raw.get("policy")

    def p(self, key, default):
        return resolve(self.base, self.raw.get(key, default))

    @property
    def questions_path(self):
        return self.p("questions", "state/questions.json")

    @property
    def inbox_reads_path(self):
        return self.p("inboxReads", "state/inbox-reads.jsonl")

    @property
    def handoffs_path(self):
        return self.p("handoffs", "state/handoffs.jsonl")

    @property
    def jobs_path(self):
        return self.p("jobs", "state/jobs")

    @property
    def overrides_dir(self):
        return self.p("statusOverrides", "agents")

    @property
    def claims_path(self):
        return self.p("claims", "state/claims")

    @property
    def payloads_path(self):
        return self.p("payloads", "payloads")

    def today(self, override=None):
        """The village's date: --today wins, then the config's pinned `today`, then the clock in `timezone`."""
        if override:
            return _date(override)
        if self.pinned_today:
            return self.pinned_today
        try:
            from zoneinfo import ZoneInfo
            return datetime.datetime.now(ZoneInfo(self.timezone)).date()
        except Exception:  # pragma: no cover - zoneinfo data missing
            return datetime.datetime.utcnow().date()

    def status_map(self, source=None):
        m = dict(DEFAULT_STATUS_MAP)
        for src in (self.task_source, source or {}):
            for k, v in (src.get("statusMap") or {}).items():
                m[str(k).lower()] = v
        return m

    def children(self, agent_id):
        return [a for a in self.agents if a.parent == agent_id]


def validate(raw):
    """Return a list of problems with a raw config dict (empty list = valid)."""
    errs = []

    def unknown(where, d, allowed):
        for k in d:
            if k not in allowed:
                errs.append(f"{where}: unknown key '{k}' (allowed: {', '.join(sorted(allowed))})")

    unknown("config", raw, TOP_KEYS)
    if raw.get("version") not in (1, None):
        errs.append("config.version: only version 1 is supported")
    h = raw.get("human")
    if not isinstance(h, dict) or not h.get("id") or not h.get("name"):
        errs.append("config.human: needs {id, name} (the person the agents work for)")
    else:
        unknown("config.human", h, {"id", "name", "cap"})
        cap = h.get("cap")
        if cap is not None and (not isinstance(cap, dict) or not set(cap) <= {"perDay", "perWeek"}):
            errs.append("config.human.cap: use {perDay: n} and/or {perWeek: n}")
    tz = raw.get("timezone", "UTC")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(tz)
    except Exception:
        errs.append(f"config.timezone: '{tz}' is not an IANA time zone (for example Europe/Berlin)")
    if raw.get("today") is not None:
        try:
            _date(raw["today"])
        except ValueError:
            errs.append("config.today: must be a date, YYYY-MM-DD")
    th = raw.get("thresholds") or {}
    unknown("config.thresholds", th, set(DEFAULT_THRESHOLDS))
    for k, v in th.items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            errs.append(f"config.thresholds.{k}: must be a whole number >= 0")
    cast = raw.get("cast") or {}
    unknown("config.cast", cast, {"max", "layout"})
    if "max" in cast and (not isinstance(cast["max"], int) or isinstance(cast["max"], bool) or cast["max"] < 1):
        errs.append("config.cast.max: must be a whole number >= 1")
    if cast.get("layout", "auto") not in ("auto", "small", "wide"):
        errs.append("config.cast.layout: one of auto, small, wide")
    rc = raw.get("redateCap", 2)
    if not isinstance(rc, int) or isinstance(rc, bool) or rc < 0:
        errs.append("config.redateCap: must be a whole number >= 0")
    _check_source("config.taskSource", raw.get("taskSource") or {"adapter": "local", "path": "tasks.yaml"}, errs, top=True)

    agents = raw.get("agents")
    if not isinstance(agents, list) or not agents:
        errs.append("config.agents: a non-empty list is required")
        return errs
    seen, colors = set(), {}
    ids = {a.get("id") for a in agents if isinstance(a, dict)}
    for i, a in enumerate(agents):
        where = f"agents[{i}]"
        if not isinstance(a, dict):
            errs.append(f"{where}: must be a mapping")
            continue
        aid = a.get("id")
        where = f"agents[{aid or i}]"
        unknown(where, a, AGENT_KEYS)
        if not isinstance(aid, str) or not ID_RE.match(aid):
            errs.append(f"{where}.id: 2-24 lowercase letters, digits or dashes, starting with a letter")
        elif aid in seen:
            errs.append(f"{where}.id: duplicate id")
        seen.add(aid)
        if isinstance(h, dict) and aid == h.get("id"):
            errs.append(f"{where}.id: clashes with human.id")
        for req in ("name", "role", "charter", "inbox"):
            if not a.get(req):
                errs.append(f"{where}.{req}: required")
        ts = a.get("taskSource")
        if not isinstance(ts, dict):
            errs.append(f"{where}.taskSource: required (at least {{}} to use the village default source)")
        else:
            _check_source(f"{where}.taskSource", ts, errs, top=False)
        sch = a.get("schedule")
        if sch is not None:
            if not isinstance(sch, dict) or sch.get("adapter") not in SCHEDULERS:
                errs.append(f"{where}.schedule.adapter: one of {', '.join(SCHEDULERS)}")
            elif not set(sch) <= {"adapter", "spec", "job"}:
                errs.append(f"{where}.schedule: keys are adapter, spec, job")
        par = a.get("parent")
        if par is not None:
            if par not in ids or par == aid:
                errs.append(f"{where}.parent: '{par}' is not another agent in this config")
            else:
                pa = next(x for x in agents if isinstance(x, dict) and x.get("id") == par)
                if pa.get("parent"):
                    errs.append(f"{where}.parent: '{par}' is itself a sub-agent; one level only")
        look = a.get("look") or {}
        unknown(f"{where}.look", look, LOOK_KEYS)
        if look.get("kind", "person") not in KINDS:
            errs.append(f"{where}.look.kind: one of {', '.join(KINDS)}")
        if look.get("hat", "none") not in HATS:
            errs.append(f"{where}.look.hat: one of {', '.join(HATS)}")
        if look.get("hairStyle", "short") not in HAIR_STYLES:
            errs.append(f"{where}.look.hairStyle: one of {', '.join(HAIR_STYLES)}")
        for ck in ("hair", "skin", "outfit", "fur", "accent"):
            if ck in look and not HEX_RE.match(str(look[ck])):
                errs.append(f"{where}.look.{ck}: a #rrggbb colour")
        st = look.get("station")
        if st is not None:
            if par is not None:
                errs.append(f"{where}.look.station: a sub-agent stands beside its parent and has no station")
            elif not isinstance(st, dict) or st.get("type") not in STATIONS:
                errs.append(f"{where}.look.station.type: one of {', '.join(STATIONS)}")
            else:
                unknown(f"{where}.look.station", st, STATION_KEYS)
        out = look.get("outfit")
        if isinstance(out, str) and par is None:
            if out.lower() in colors:
                errs.append(f"{where}.look.outfit: {out} is already used by '{colors[out.lower()]}'; pick a colour no other agent uses")
            colors[out.lower()] = aid
    return errs


def _check_source(where, src, errs, top):
    allowed = {"adapter", "path", "filter", "statusMap", "repo", "fixture", "database", "properties", "tokenEnv"}
    for k in src:
        if k not in allowed:
            errs.append(f"{where}: unknown key '{k}'")
    ad = src.get("adapter")
    if top and ad not in TASK_ADAPTERS:
        errs.append(f"{where}.adapter: one of {', '.join(TASK_ADAPTERS)}")
    if not top and ad is not None and ad not in TASK_ADAPTERS:
        errs.append(f"{where}.adapter: one of {', '.join(TASK_ADAPTERS)}")
    for k, v in (src.get("statusMap") or {}).items():
        if v not in NORMAL_STATUSES:
            errs.append(f"{where}.statusMap.{k}: maps to '{v}', which is not one of {', '.join(NORMAL_STATUSES)}")


def load(path):
    path = pathlib.Path(path)
    if not path.is_file():
        raise ConfigError([f"config not found: {path}"])
    raw = _load_raw(path)
    errs = validate(raw)
    if errs:
        raise ConfigError(errs)
    return Config(path, raw)
