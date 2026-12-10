#!/usr/bin/env python3
"""Fail if the tree holds anything shaped like a secret or real contact detail.

    python3 scripts/scan-secrets.py [root]     (exit 0 clean, 1 on any hit)

Looks for: API keys and tokens (sk-, ghp_, gho_, github_pat_, xox*, AKIA, JWTs), private key blocks,
32-hex ids (the shape of many workspace ids), email addresses outside reserved domains, and phone
numbers outside the fictional 555-01xx range. Skips .git, node_modules, dist and binary files.
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
SKIP = {".git", "node_modules", "dist", "__pycache__", ".venv", "venv", "build"}
RESERVED = re.compile(r"@([a-z0-9-]+\.)*(example\.(com|org|net|edu)|example|test|invalid|localhost)$", re.I)
PATTERNS = {
    "token": re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16})"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "32-hex id": re.compile(r"\b[0-9a-f]{32}\b"),
    "phone": re.compile(r"(?<![\w.-])\+?\d{1,3}[ .-]?\(?\d{2,4}\)?[ .-]\d{3,4}[ .-]\d{4}\b"),
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
hits = 0
for f in sorted(root.rglob("*")):
    if not f.is_file() or any(p in SKIP for p in f.relative_to(root).parts) or f.name == "package-lock.json":
        continue
    b = f.read_bytes()
    if b"\0" in b[:4096]:
        continue
    for n, line in enumerate(b.decode("utf-8", "replace").splitlines(), 1):
        for name, p in PATTERNS.items():
            for m in p.finditer(line):
                if name == "phone" and re.search(r"555[ .-]?01\d\d", m.group(0)):
                    continue
                print(f"{f.relative_to(root)}:{n}: {name}: {m.group(0)[:40]}")
                hits += 1
        for m in EMAIL.finditer(line):
            if not RESERVED.search(m.group(0)):
                print(f"{f.relative_to(root)}:{n}: email outside reserved domains: {m.group(0)}")
                hits += 1
print(f"scan-secrets: {hits} hit(s)")
sys.exit(1 if hits else 0)
