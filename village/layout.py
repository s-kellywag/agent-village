"""Place the cast in the scene. Every object registers the box it occupies, and the build refuses
any overlap, so "nothing stands on anything" is checked, not eyeballed.

Scenes keep one 16:9 shape:  small 384 x 216 (two rows)  and  wide 480 x 270 (three rows).
`cast.layout: auto` takes the smallest scene whose rows hold the cast; the scene never shrinks a
character and never drops the pond (a fixed feature of every scene). If no scene holds the cast, the
build stops with "the village is full" and says to lower cast.max.

A place is one top-level agent: its station on the left, the character, then any seated sub-agents
standing beside it at a smaller size. Name tags sit under the feet (sub-agents' one line lower).
"""
from .errors import BuildError

SCENES = {
    "small": {"W": 384, "H": 216, "rows": [100, 174]},
    "wide": {"W": 480, "H": 270, "rows": [100, 172, 244]},
}
SKY = 44                 # the band at the top: sky, hills and the pond; no place may enter it
MARGIN = 8
CHAR_W, CHAR_H = 32, 50  # character box incl. hat and state effects (feet-centre at x+10)
COMP_DX, COMP_W, COMP_H = 34, 24, 40
STATIONS = {             # width, height of each station's drawing (the template draws inside these)
    "library": (30, 40), "desk": (28, 22), "workshop": (30, 34), "mailbox": (18, 26), "noticeboard": (28, 32),
    "greenhouse": (32, 32), "telescope": (24, 34), "chest": (24, 16), "easel": (22, 34), "signpost": (20, 30),
}
GAP = 3


def tag_width(text, small=False):
    """A generous estimate of a name tag's width in scene pixels (the browser re-checks real tags)."""
    return round(len(text) * (2.4 if small else 2.8) + 8)


def _comp_offsets(agent, companions):
    """x offsets (from the parent's feet) of each sub-agent. Sub-agent tags share one line under the
    parent's tag, so neighbours are spaced far enough apart that their tags never touch."""
    offs, prev_x, prev_w = [], 0, CHAR_W - 10
    for c in companions:
        w = tag_width(c.name, True)
        if not offs:
            x = max(COMP_DX, w // 2 + 12)
        else:
            x = max(prev_x + COMP_DX - 10, prev_x + (prev_w + w) // 2 + 3)
        offs.append(x)
        prev_x, prev_w = x, w
    return offs


def place_width(agent, companions):
    st = (agent.look or {}).get("station")
    sw = STATIONS[st["type"]][0] + GAP if st else 0
    cx = sw + 10
    right = max(cx + CHAR_W - 10, cx + tag_width(agent.name) // 2)
    for c, off in zip(companions, _comp_offsets(agent, companions)):
        right = max(right, cx + off + COMP_W - 8, cx + off + tag_width(c.name, True) // 2 + 1)
    left_overhang = max(0, tag_width(agent.name) // 2 - cx)
    return right + left_overhang


def _boxes_for(agent, companions, left, feet):
    st = (agent.look or {}).get("station")
    out, rec = [], {}
    tw = tag_width(agent.name)
    sw = STATIONS[st["type"]][0] + GAP if st else 0
    left += max(0, tw // 2 - (sw + 10))          # a tag wider than station + character overhangs left: shift right
    if st:
        w, h = STATIONS[st["type"]]
        out.append({"g": agent.id, "k": "station", "x": left, "y": feet - h, "w": w, "h": h})
    cx = left + sw + 10
    out.append({"g": agent.id, "k": "char", "x": cx - 10, "y": feet - CHAR_H, "w": CHAR_W, "h": CHAR_H + 1})
    tag = {"g": agent.id, "k": "tag", "x": cx - tw // 2, "y": feet + 3, "w": tw, "h": 8}
    out.append(tag)
    rec[agent.id] = {"pos": [cx, feet], "scale": 1, "station": dict(st, box=out[0]) if st else None,
                     "tagBox": tag, "hit": {"x": cx - 10, "y": feet - 34, "w": 22, "h": 36}}
    for c, off in zip(companions, _comp_offsets(agent, companions)):
        ccx = cx + off
        out.append({"g": c.id, "k": "char", "x": ccx - 8, "y": feet - COMP_H, "w": COMP_W - 6, "h": COMP_H + 1})
        ctw = tag_width(c.name, True)
        ctag = {"g": c.id, "k": "tag", "x": ccx - ctw // 2, "y": feet + 12, "w": ctw, "h": 7}
        out.append(ctag)
        rec[c.id] = {"pos": [ccx, feet], "scale": 0.75, "station": None, "tagBox": ctag,
                     "hit": {"x": ccx - 8, "y": feet - 26, "w": 16, "h": 28}}
    return out, rec


def overlaps(boxes):
    found = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if a["g"] == b["g"]:
                continue
            if a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]:
                found.append(f"{a['g']}:{a['k']} x {b['g']}:{b['k']}")
    return found


def _pack(scene, places):
    """places: list of (agent, companions, width). Returns rows of places or None if they do not fit.
    Four or more places are balanced over the scene's rows (at most ceil(n / rows) to a row), so a
    small household does not stand in one crowded line with empty grass below it."""
    usable = scene["W"] - 2 * MARGIN
    per_row = -(-len(places) // len(scene["rows"])) if len(places) >= 4 else len(places)
    rows, cur, used = [], [], 0
    for p in places:
        need = p[2] + (GAP * 2 if cur else 0)
        if cur and (used + need > usable or len(cur) >= per_row):
            rows.append(cur)
            cur, used = [], 0
            need = p[2]
        if p[2] > usable:
            return None
        cur.append(p)
        used += need
    if cur:
        rows.append(cur)
    return rows if len(rows) <= len(scene["rows"]) else None


def place(config, shown_ids):
    """Lay out the seated agents. Returns (layout dict, {agent id: placement})."""
    by = config.by_id
    tops = [a for a in config.agents if a.id in shown_ids and not a.parent]
    places = []
    for a in tops:
        comps = [c for c in config.agents if c.parent == a.id and c.id in shown_ids]
        places.append((a, comps, place_width(a, comps)))
    want = (config.cast or {}).get("layout", "auto")
    names = ["small", "wide"] if want == "auto" else [want]
    tried = []
    for name in names:
        try:
            return _place_in(config, shown_ids, by, places, name)
        except _NoFit as e:
            tried.append(f"{name}: {e}")
    raise BuildError([f"the village is full: {len(places)} places do not fit ({'; '.join(tried)}); "
                      "lower cast.max (agents beyond it rest off-stage) or use layout: wide"])


class _NoFit(Exception):
    pass


def _place_in(config, shown_ids, by, places, name):
    scene = SCENES[name]
    rows = _pack(scene, places)
    if rows is None:
        raise _NoFit("the rows are full")
    boxes, recs = [], {}
    pond = {"g": "pond", "k": "pond", "x": scene["W"] - 104, "y": 14, "w": 92, "h": 26}
    boxes.append(pond)
    n_rows = len(rows)
    # spread the used rows over the scene: with fewer rows than the scene has, keep them centred
    feet_list = scene["rows"][:n_rows] if n_rows == len(scene["rows"]) else _spread(scene, n_rows)
    for row, feet in zip(rows, feet_list):
        total = sum(p[2] for p in row)
        slack = scene["W"] - 2 * MARGIN - total
        gap = slack / (len(row) + 1)
        x = MARGIN + gap
        for a, comps, w in row:
            b, r = _boxes_for(a, comps, round(x), feet)
            boxes.extend(b)
            recs.update(r)
            x += w + gap
    bad = overlaps(boxes)
    if bad:
        raise _NoFit("objects overlap: " + "; ".join(bad[:6]))
    for b in boxes:
        if b["x"] < 0 or b["y"] < 0 or b["x"] + b["w"] > scene["W"] or b["y"] + b["h"] > scene["H"]:
            raise _NoFit(f"{b['g']}:{b['k']} leaves the scene")
        if b["k"] != "pond" and b["y"] < SKY - 4 and b["k"] != "tag":
            raise _NoFit(f"{b['g']}:{b['k']} reaches into the sky band")
    trees = _decorate(scene, boxes)
    missing = [i for i in shown_ids if i in by and i not in recs]
    if missing:
        raise _NoFit(f"no place for {', '.join(missing)}")
    return {"name": name, "W": scene["W"], "H": scene["H"], "sky": SKY, "pond": pond, "trees": trees, "boxes": boxes}, recs


def _spread(scene, n):
    top, bottom = SKY + CHAR_H + 10, scene["H"] - 28
    if n == 1:
        return [round((top + bottom) / 2)]
    step = (bottom - top) / (n - 1)
    return [round(top + i * step) for i in range(n)]


def _decorate(scene, boxes):
    """Trees from a fixed list of spots; any that would touch a registered box or another tree is dropped."""
    W, H = scene["W"], scene["H"]
    spots = [(6, 52), (W - 20, 60), (W // 2 - 8, 50), (8, H - 26), (W - 22, H - 24), (W // 3, H - 18), (2 * W // 3, H - 20),
             (W // 4, 56), (3 * W // 4, 54)]
    keep = []
    for x, y in spots:
        t = {"g": "tree", "k": "tree", "x": x, "y": y - 18, "w": 14, "h": 20}
        if t["y"] < 0 or t["y"] + t["h"] > H:
            continue
        if overlaps([t] + boxes) or overlaps([t] + [dict(k, g="tree-kept") for k in keep]):
            continue
        keep.append(t)
    boxes.extend(keep)
    return [{"x": t["x"], "y": t["y"]} for t in keep]
