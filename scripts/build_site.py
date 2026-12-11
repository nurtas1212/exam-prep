#!/usr/bin/env python3
"""Собрать мультипредметный офлайн-тренажёр: главную и по странице на предмет.

Читает subjects.json, темы и банки; вшивает данные в шаблоны и пишет dist/.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

BASE = Path(__file__).resolve().parent.parent
CONFIG = BASE / "subjects.json"
TEMPLATES = BASE / "templates"
DIST = BASE / "dist"
LEADERBOARD_CONFIG = BASE / "leaderboard.config.json"
EXAM_COUNT = 20
PRACTICE_COUNT = 20
MINUTES = 36


def mix(a: str, b: str, ratio: float) -> str:
    """Смешать два #rrggbb цвета: ratio 0 → a, 1 → b."""
    a = a.lstrip("#")
    b = b.lstrip("#")
    out = []
    for i in range(3):
        av = int(a[i * 2:i * 2 + 2], 16)
        bv = int(b[i * 2:i * 2 + 2], 16)
        out.append(round(av + (bv - av) * ratio))
    return "#" + "".join(f"{v:02x}" for v in out)


def svg_uri(svg: str) -> str:
    return "data:image/svg+xml," + quote(svg, safe="")


def theme_css(theme: dict) -> str:
    accent = theme["accent"]
    accent2 = theme.get("accent2", accent)
    soft = mix(accent, "#ffffff", 0.86)
    dark_accent = mix(accent, "#ffffff", 0.35)
    dark_soft = mix(accent, "#0b1112", 0.72)
    pattern = svg_uri(theme["patternSvg"])
    return (
        ":root{"
        f"--sub-accent:{accent};--accent2:{accent2};--gold:{theme.get('gold', '#a87922')};"
        f"--wipe-color:{accent};--pattern:url(\"{pattern}\");"
        "}"
        f"html[data-theme=\"light\"]{{--accent:{accent};--accent-soft:{soft};--accent-ink:#ffffff;}}"
        f"html[data-theme=\"dark\"]{{--accent:{dark_accent};--accent-soft:{dark_soft};}}"
        "body::after{content:\"\";position:fixed;inset:0;z-index:-1;pointer-events:none;"
        "background-image:var(--pattern);background-size:460px 460px;opacity:.6}"
        "[data-theme=\"dark\"] body::after{opacity:.3}"
    )


def leaderboard_config() -> dict:
    """Supabase leaderboard settings: env wins over leaderboard.config.json."""
    raw = {}
    if LEADERBOARD_CONFIG.exists():
        raw = load_json(LEADERBOARD_CONFIG)
    url = (os.environ.get("SUPABASE_URL") or raw.get("supabaseUrl", "")).strip().rstrip("/")
    anon_key = (os.environ.get("SUPABASE_ANON_KEY") or raw.get("anonKey", "")).strip()
    table = (os.environ.get("SUPABASE_TABLE") or raw.get("table", "")).strip() or "leaderboard_entries"
    return {
        "supabaseUrl": url,
        "anonKey": anon_key,
        "table": table,
        "enabled": bool(url and anon_key),
    }


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def subjects_nav(subjects: list[dict], current: str) -> str:
    parts = []
    for s in subjects:
        cls = "subject-link active" if s["id"] == current else "subject-link"
        dot = f'<span class="dot-sub" style="--sub-accent:{s["_accent"]}"></span>'
        parts.append(f'<a class="{cls}" href="{s["file"]}" data-subject-link>{dot}{s["name"]}</a>')
    parts.append('<a class="subject-link" href="index.html" data-subject-link>Все предметы</a>')
    return "".join(parts)


def replace(html: str, marker: str, value: str, origin: str) -> str:
    if marker not in html:
        raise SystemExit(f"{origin}: marker {marker} not found")
    return html.replace(marker, value)


def wipe_uri(theme: dict) -> str:
    svg = theme.get("patternSvg", "")
    svg = re.sub(r"#[0-9a-fA-F]{6}\b", "#ffffff", svg)
    svg = re.sub(r"opacity='[0-9.]+'", "opacity='.5'", svg)
    svg = re.sub(r'opacity="[0-9.]+"', 'opacity=".5"', svg)
    return svg_uri(svg)

def build_subject(subject: dict, subjects: list[dict], theme: dict) -> Path:
    bank = load_json(BASE / subject["bank"])
    meta = bank.setdefault("meta", {})
    meta.update({
        "lang": subject["lang"],
        "theme": subject["id"],
        "title": f'{subject["name"]} · Экзамен-2026',
        "subtitle": f'Экзамен-2026 · {subject["name"]}',
        "storageKey": subject["storageKey"],
        "filePrefix": subject["filePrefix"],
        "examCount": EXAM_COUNT,
        "practiceCount": PRACTICE_COUNT,
        "minutes": MINUTES,
    })
    if subject["id"] == "history":
        meta["migrateFrom"] = ["kzhist.progress.9-4-11.v1"]
    meta["leaderboard"] = leaderboard_config()
    meta["subjectStores"] = [
        {"id": s["id"], "name": s["name"], "nameEn": s["nameEn"], "storageKey": s["storageKey"]}
        for s in subjects
    ]
    meta["allThemes"] = []
    for _s in subjects:
        _theme = load_json(BASE / _s["theme"])
        meta["allThemes"].append({
            "id": _s["id"],
            "accent": _theme["accent"],
            "icon": _theme.get("icon", ""),
            "pattern": f'url("{svg_uri(_theme["patternSvg"])}")',
            "patternWipe": f'url("{wipe_uri(_theme)}")',
        })

    html = (TEMPLATES / "quiz.html").read_text(encoding="utf-8")
    html = replace(html, "__HTML_LANG__", subject["lang"], "quiz.html")
    html = replace(html, "__PAGE_TITLE__", f'{subject["name"]} · Экзамен-2026', "quiz.html")
    html = replace(html, "__BRAND_MARK__", theme["icon"], "quiz.html")
    html = replace(html, "__BRAND_TITLE__", subject["name"], "quiz.html")
    html = replace(html, "__SUBJECTS_NAV__", subjects_nav(subjects, subject["id"]), "quiz.html")
    html = replace(html, "__THEME_CSS__", theme_css(theme), "quiz.html")
    html = replace(html, "__FOOTER__", f'Экзамен-2026 · {subject["name"]} · офлайн', "quiz.html")

    payload = {"meta": meta, "questions": bank.get("questions", [])}
    data_js = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = replace(html, "__QUIZ_DATA__", data_js, "quiz.html")

    out = DIST / subject["file"]
    out.write_text(html, encoding="utf-8")
    print(f"{out.name}: {len(payload['questions'])} questions ({out.stat().st_size / 1024:.0f} KiB)")
    return out


def build_index(subjects: list[dict]) -> Path:
    data = []
    for s in subjects:
        bank = load_json(BASE / s["bank"])
        theme = load_json(BASE / s["theme"])
        data.append({
            "id": s["id"],
            "name": s["name"],
            "nameEn": s["nameEn"],
            "file": s["file"],
            "exam": s["exam"],
            "storageKey": s["storageKey"],
            "accent": theme["accent"],
            "accent2": theme.get("accent2", theme["accent"]),
            "soft": mix(theme["accent"], "#ffffff", 0.86),
            "icon": theme["icon"],
            "count": len(bank.get("questions", [])),
        })
    html = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = replace(html, "__SUBJECTS_DATA__", payload, "index.html")
    leaderboard = json.dumps(leaderboard_config(), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = replace(html, "__LEADERBOARD_CONFIG__", leaderboard, "index.html")
    out = DIST / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"{out.name}: {len(data)} subjects ({out.stat().st_size / 1024:.0f} KiB)")
    return out


def main() -> int:
    config = load_json(CONFIG)
    subjects = config["subjects"]
    DIST.mkdir(parents=True, exist_ok=True)
    (DIST / ".nojekyll").write_text("", encoding="utf-8")
    for s in subjects:
        theme = load_json(BASE / s["theme"])
        s["_accent"] = theme["accent"]
    for s in subjects:
        theme = load_json(BASE / s["theme"])
        build_subject(s, subjects, theme)
    build_index(subjects)
    ach_src = BASE / "ach"
    if ach_src.is_dir():
        shutil.copytree(ach_src, DIST / "ach", dirs_exist_ok=True)
    img_src = BASE / "img"
    if img_src.is_dir():
        shutil.copytree(img_src, DIST / "img", dirs_exist_ok=True)
    js_src = BASE / "js"
    if js_src.is_dir():
        shutil.copytree(js_src, DIST / "js", dirs_exist_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
