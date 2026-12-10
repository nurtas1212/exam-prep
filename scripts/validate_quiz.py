#!/usr/bin/env python3
"""Проверить банки вопросов экзамен-тренажёра.

Схема, ключи, дубликаты. Пустой банк — предупреждение (материалы ещё не
загружены), а не ошибка. Для истории можно дополнительно проверить цитаты,
если рядом лежит кэш страниц (--pages).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CONFIG = BASE / "subjects.json"
LETTERS = "ABCDEF"


def norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[^\wәғқңөұүһі+\-−=><]+", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> list[str]:
    return re.findall(r"\w+", norm(s), flags=re.UNICODE)


def quote_grounded(quote: str, text: str) -> tuple[bool, float]:
    qn, pn = norm(quote), norm(text)
    if not qn or not pn:
        return False, 0.0
    if qn in pn:
        return True, 1.0
    qt = tokens(quote)
    if len(qt) < 4:
        return False, 0.0
    pt = set(tokens(text))
    hit = sum(1 for t in qt if t in pt)
    return (hit / len(qt)) >= 0.70, hit / len(qt)


def page_text(pages: Path, book: str, page: int) -> str | None:
    path = pages / book / f"p{page:04d}.json"
    if not path.exists():
        return None
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("text") or "")
    except Exception:
        return None


def check_bank(name: str, data: dict, pages: Path | None, offset: dict[str, int]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    questions = data.get("questions", [])
    if not questions:
        warnings.append(f"{name}: банк пуст (материалы ещё не загружены)")
        return errors, warnings

    ids: set[str] = set()
    stems: dict[str, str] = {}
    by_answer: Counter = Counter()
    for i, q in enumerate(questions, 1):
        qid = q.get("id")
        tag = f"{name} #{i} {qid or '?'}"
        if not qid or not isinstance(qid, str):
            errors.append(f"{tag}: missing id")
            continue
        if qid in ids:
            errors.append(f"{tag}: duplicate id")
        ids.add(qid)
        stem = str(q.get("stem") or "").strip()
        if len(stem) < 8:
            errors.append(f"{tag}: stem too short")
        sn = norm(stem)
        if sn in stems and stems[sn] != qid:
            warnings.append(f"{tag}: duplicate stem with {stems[sn]}")
        stems.setdefault(sn, qid)

        options = q.get("options")
        if not isinstance(options, list) or not (2 <= len(options) <= 6):
            errors.append(f"{tag}: options must be 2..6")
            continue
        clean = [str(o).strip() for o in options]
        if any(not o for o in clean):
            errors.append(f"{tag}: empty option")
        if len({norm(o) for o in clean}) != len(clean):
            errors.append(f"{tag}: duplicate options")
        answers = q.get("answers")
        if not isinstance(answers, list) or not answers:
            errors.append(f"{tag}: answers empty")
            continue
        if len(set(answers)) != len(answers):
            errors.append(f"{tag}: duplicate answers")
        if any(not isinstance(a, int) or not (0 <= a < len(clean)) for a in answers):
            errors.append(f"{tag}: answer index out of range")
            continue
        if len(answers) > 1:
            warnings.append(f"{tag}: multiple answers {answers}")
        by_answer[LETTERS[answers[0]]] += 1

        src = q.get("source") or {}
        quote = str(src.get("quote") or "").strip()
        page = src.get("page")
        if page is not None and (not isinstance(page, int) or page < 1):
            errors.append(f"{tag}: source.page must be a positive int")
        if pages is not None and quote:
            book = str(q.get("book") or "unknown")
            if not isinstance(page, int):
                errors.append(f"{tag}: quote present without source.page")
            else:
                cache = page + offset.get(book, 0)
                text = page_text(pages, book, cache)
                if text is None:
                    warnings.append(f"{tag}: page cache missing for {book} p{page}")
                else:
                    ok, score = quote_grounded(quote, text)
                    if not ok:
                        errors.append(f"{tag}: quote not grounded on {book} p{page} (overlap {score:.2f})")

    total = sum(by_answer.values())
    if total >= 10:
        top, n = by_answer.most_common(1)[0]
        if n / total > 0.60:
            warnings.append(f"{name}: answer {top} is {n}/{total} ({n/total:.0%}) — check balance")
    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", type=Path, action="append", help="проверить только этот банк")
    ap.add_argument("--pages", type=Path, help="кэш страниц для проверки цитат")
    ap.add_argument("--offset", default="9-klass:1,8-klass:0", help="смещение печатная→кэш")
    args = ap.parse_args()

    offset = {}
    for pair in args.offset.split(","):
        if ":" in pair:
            k, v = pair.split(":")
            offset[k.strip()] = int(v)

    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    targets = []
    if args.bank:
        for p in args.bank:
            targets.append((p.stem, p))
    else:
        for s in config["subjects"]:
            targets.append((s["id"], BASE / s["bank"]))

    all_errors: list[str] = []
    all_warnings: list[str] = []
    total_questions = 0
    for name, path in targets:
        if not path.exists():
            all_errors.append(f"{name}: bank not found: {path}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        total_questions += len(data.get("questions", []))
        errors, warnings = check_bank(name, data, args.pages, offset)
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        print(f"{name}: {len(data.get('questions', []))} questions, {len(errors)} errors, {len(warnings)} warnings")

    for w in all_warnings:
        print(f"WARN {w}")
    for e in all_errors:
        print(f"ERROR {e}", file=sys.stderr)
    print(f"total: {total_questions} questions")
    if all_errors:
        print(f"FAIL: {len(all_errors)} error(s), {len(all_warnings)} warning(s)", file=sys.stderr)
        return 1
    print(f"OK: 0 errors, {len(all_warnings)} warnings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
