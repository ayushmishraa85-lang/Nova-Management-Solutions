#!/usr/bin/env python3
"""
apply_forensics_patch.py — wires the Data Forensics Engine into streamlit_app.py.

Run from the repo root (e.g. in Codespaces):   python apply_forensics_patch.py

* Edits are applied programmatically against the REAL file bytes (no retyping).
* Every anchor must match exactly once, otherwise NOTHING is written.
* A backup (streamlit_app.py.bak_forensics) is made, the result is compile-checked,
  and the backup is restored automatically if the check fails.
* Idempotent: running it twice does nothing the second time.
"""
import os, py_compile, shutil, sys

APP = "streamlit_app.py"
BAK = APP + ".bak_forensics"

IMPORT_ANCHOR = "    render_reports_page = None\n    _REPORTS_UI_AVAILABLE = False\n"
IMPORT_ADD = '''try:
    from modules.forensics.ui import render_forensics_page
    _FORENSICS_UI_AVAILABLE = True
except Exception:                      # never let the new module take the whole app down
    render_forensics_page = None
    _FORENSICS_UI_AVAILABLE = False
'''
NAV_ANCHOR = '    "Reports",\n]\n'
NAV_NEW = '    "Reports",\n    "Data Forensics",\n]\n'
GROUP_ANCHOR = '        ("Reports",                "summarize"),\n'
GROUP_NEW = GROUP_ANCHOR + '        ("Data Forensics",         "fact_check"),\n'
RENDER_ANCHOR = '        "Report Engine module not found — add render_reports_page.py to the report/ package.")),\n}\n'
RENDER_NEW = '''        "Report Engine module not found — add render_reports_page.py to the report/ package.")),
    "Data Forensics": (lambda: render_forensics_page(
        df_raw,
        (st.session_state.get("_active_dataset_meta") or {}).get("name", "Active dataset"),
        use_ai_mode, api_key,
    )) if _FORENSICS_UI_AVAILABLE else (lambda: st.error(
        "Data Forensics module not found — add the modules/forensics package to the repo.")),
}
'''


def die(msg):
    print("✗ " + msg); sys.exit(1)


def patch_app():
    if not os.path.exists(APP):
        die(f"{APP} not found — run this from the repo root.")
    src = open(APP, encoding="utf-8").read()
    if "render_forensics_page" in src:
        print("• streamlit_app.py already patched — skipping."); return False
    for name, a in [("import block", IMPORT_ANCHOR), ("NAV_PAGES", NAV_ANCHOR), ("NAV_GROUPS", GROUP_ANCHOR), ("_PAGE_RENDERERS", RENDER_ANCHOR)]:
        n = src.count(a)
        if n != 1:
            die(f"Anchor for {name} matched {n} times (expected 1). streamlit_app.py has changed since this patch was written — nothing was modified.")
    new = (src.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + IMPORT_ADD)
              .replace(NAV_ANCHOR, NAV_NEW).replace(GROUP_ANCHOR, GROUP_NEW).replace(RENDER_ANCHOR, RENDER_NEW))
    shutil.copy2(APP, BAK)
    open(APP, "w", encoding="utf-8", newline="").write(new)
    try:
        py_compile.compile(APP, doraise=True)
    except py_compile.PyCompileError as e:
        shutil.copy2(BAK, APP); die(f"Patched file failed to compile; original restored. {e}")
    print(f"✓ streamlit_app.py patched (+{len(new) - len(src)} bytes). Backup: {BAK}")
    return True


def patch_gitignore():
    want = [".novams_history/", "node_modules/", "/secrets.toml", "dist/", "*.log"]
    cur = open(".gitignore").read() if os.path.exists(".gitignore") else ""
    have = {l.strip() for l in cur.splitlines()}
    add = [w for w in want if w not in have]
    if add:
        with open(".gitignore", "a") as f:
            f.write(("" if cur.endswith("\n") or not cur else "\n") + "\n# Forensics engine / repo hygiene\n" + "\n".join(add) + "\n")
        print(f"✓ .gitignore: added {add}")


def patch_requirements():
    need = {"pandas": "pandas>=2.0,<3.0", "numpy": "numpy", "scipy": "scipy", "plotly": "plotly", "openpyxl": "openpyxl>=3.1",
            "reportlab": "reportlab>=4.0", "streamlit": "streamlit", "requests": "requests"}
    lines = open("requirements.txt").read().splitlines() if os.path.exists("requirements.txt") else []
    seen, out = set(), []
    for l in lines:
        name = l.strip().split(">")[0].split("<")[0].split("=")[0].split("[")[0].lower()
        if not l.strip() or name in seen:
            continue
        seen.add(name); out.append(l.strip())
    for k, v in need.items():
        if k not in seen:
            out.append(v)
    open("requirements.txt", "w").write("\n".join(out) + "\n")
    print("✓ requirements.txt: de-duplicated, forensics dependencies ensured")


if __name__ == "__main__":
    for p in ("modules/forensics/ui.py", "database/investigation_history.py"):
        if not os.path.exists(p):
            die(f"{p} is missing — copy the modules/ and database/ folders into the repo first.")
    for pkg in ("modules/__init__.py", "database/__init__.py"):
        if not os.path.exists(pkg):                       # never overwrite an existing package file
            open(pkg, "w").close(); print(f"✓ created {pkg}")
    patch_app(); patch_gitignore(); patch_requirements()
    print("\nNext:\n  python -m pytest -q tests/test_forensics.py\n  git add modules database tests apply_forensics_patch.py streamlit_app.py .gitignore requirements.txt\n"
          "  git commit -m 'Add Data Forensics Engine' && git push")
