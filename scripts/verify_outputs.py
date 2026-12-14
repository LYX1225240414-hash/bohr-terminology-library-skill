#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_outputs.py -- 独立复核产物（评委视角，不复用内核的判定结果）。

用法：
    python3 scripts/verify_outputs.py <输出目录> <case_input.json>

只读产物 + 原始材料，逐项重算：
  1. 八件产物齐全，JSON 可解析；
  2. counts 与数组长度一致（terms/pending/sources/evidence/changes）；
  3. 称呼与 ID：term_id 唯一、evidence_id 唯一、引用闭合（term↔evidence）；
  4. 证据字面命中：每条 quote 回原文件重新定位，行号必须与 locator 一致；
  5. 评审状态可复算：verified_pair_in_material 必须在原文同窗口内同时出现中英文；
  6. 词形唯一：归一后 (zh,en) 不得重复；
  7. 待补证原因码在契约枚举内；
  8. summary.md 里每个数字都能在 JSON 产物中找到。
退出码 0 = problems 0。
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

REQUIRED = ("terms.json", "pending.json", "sources.json", "evidence.json",
            "changes.json", "run-log.json", "summary.md", "result.json")
REVIEW_LEVELS = {"verified_pair_in_material", "verified_definition_only", "needs_external_source"}


def read_text(p: Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def norm_key(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000]+", "", s)
    return "".join(ch for ch in s if ch not in "，。、；：,.;:!?！？\"'“”‘’（）()《》<>")


def locate(text: str, quote: str):
    q = (quote or "").strip()
    if not q:
        return None
    i = text.find(q)
    if i >= 0:
        return i, i + len(q), True
    chars, idx = [], []
    for k, ch in enumerate(text):
        if ch.isspace():
            continue
        chars.append(ch)
        idx.append(k)
    cq = "".join(ch for ch in q if not ch.isspace())
    j = "".join(chars).find(cq)
    if j < 0:
        return None
    return idx[j], idx[j + len(cq) - 1] + 1, False


def paired(text: str, zh: str, en: str, window: int = 80) -> bool:
    low = text.lower()
    for m in re.finditer(re.escape(zh), text):
        if en.lower() in low[max(0, m.start() - 8): m.end() + window]:
            return True
    return False


def main(out_dir: str, case_path: str) -> int:
    out = Path(out_dir)
    case_file = Path(case_path)
    case = json.loads(read_text(case_file))
    base = case_file.parent
    problems = []

    for name in REQUIRED:
        if not (out / name).is_file():
            problems.append("缺产物 %s" % name)
    if problems:
        return report(problems)

    def j(name):
        return json.loads(read_text(out / name))

    terms_doc, pend_doc = j("terms.json"), j("pending.json")
    src_doc, ev_doc, chg_doc = j("sources.json"), j("evidence.json"), j("changes.json")
    result, runlog, summary = j("result.json"), j("run-log.json"), read_text(out / "summary.md")

    terms, pend = terms_doc["terms"], pend_doc["pending"]
    sources, evidence, changes = src_doc["sources"], ev_doc["evidence"], chg_doc["changes"]

    # 1 counts
    pairs = [("terms", len(terms), terms_doc["counts"]["terms"]),
             ("pending", len(pend), terms_doc["counts"]["pending"]),
             ("sources", len(sources), terms_doc["counts"]["sources"]),
             ("evidence", len(evidence), terms_doc["counts"]["evidence"]),
             ("changes", len(changes), terms_doc["counts"]["changes"])]
    for label, actual, declared in pairs:
        if actual != declared:
            problems.append("计数不一致 %s: 实际 %d / 声明 %d" % (label, actual, declared))
    if result["result"]["terms_count"] != len(terms):
        problems.append("result.terms_count 与 terms.json 不符")
    if result["result"]["pending_count"] != len(pend):
        problems.append("result.pending_count 与 pending.json 不符")
    if result["result"]["evidence_count"] != len(evidence):
        problems.append("result.evidence_count 与 evidence.json 不符")
    if result["result"]["sources_count"] != len(sources):
        problems.append("result.sources_count 与 sources.json 不符")
    if result.get("case_id") != case.get("case_id"):
        problems.append("result.case_id=%s 与输入 %s 不符" % (result.get("case_id"), case.get("case_id")))

    # 2 字段完整性
    need = ("term_id", "zh", "en", "subfield", "definition", "usage_boundary",
            "evidence_ids", "status", "review_status")
    seen = set()
    for t in terms:
        for k in need:
            if k not in t:
                problems.append("%s 缺字段 %s" % (t.get("term_id"), k))
        if t["term_id"] in seen:
            problems.append("term_id 重复：%s" % t["term_id"])
        seen.add(t["term_id"])
        if t["review_status"] not in REVIEW_LEVELS:
            problems.append("%s 评审状态非法：%s" % (t["term_id"], t["review_status"]))
        if not t["definition"].strip() or not t["usage_boundary"].strip():
            problems.append("%s 定义或边界为空" % t["term_id"])

    # 3 引用闭合
    ev_ids = {e["evidence_id"] for e in evidence}
    if len(ev_ids) != len(evidence):
        problems.append("evidence_id 有重复")
    for t in terms:
        for eid in t["evidence_ids"]:
            if eid not in ev_ids:
                problems.append("%s 引用了不存在的证据 %s" % (t["term_id"], eid))
        if not t["evidence_ids"] and t["review_status"] != "needs_external_source":
            problems.append("%s 无证据却标记为 %s" % (t["term_id"], t["review_status"]))
    for e in evidence:
        for tid in e["term_ids"]:
            if tid not in seen:
                problems.append("%s 的证据指向不存在的条目 %s" % (e["evidence_id"], tid))

    # 4/5 证据回原文
    src_by_id = {s["source_id"]: s for s in sources}
    texts = {}
    for s in sources:
        p = s.get("path")
        if not p:
            continue
        holder = s.get("declared_in") or ""
        src_base = (base / holder).resolve().parent if holder else base
        fp = Path(p) if Path(p).is_absolute() else (src_base / p)
        if fp.is_file():
            texts[s["source_id"]] = read_text(fp)
    for e in evidence:
        sid = e["source_id"]
        if sid not in src_by_id:
            problems.append("%s 的来源 %s 未在 sources.json 声明" % (e["evidence_id"], sid))
            continue
        if sid not in texts:
            problems.append("%s 的来源文件不可读（%s）" % (e["evidence_id"], src_by_id[sid].get("path")))
            continue
        text = texts[sid]
        loc = locate(text, e["quote"])
        if not loc:
            problems.append("%s 引文无法回原文定位：%s" % (e["evidence_id"], e["quote"][:30]))
            continue
        start, end, _exact = loc
        line = text.count("\n", 0, start) + 1
        if line != e["locator"]["line_start"]:
            problems.append("%s 行号不符：复算 %d / 记录 %d" % (e["evidence_id"], line, e["locator"]["line_start"]))
        if end - start != e["locator"]["char_end"] - e["locator"]["char_start"]:
            problems.append("%s 字符区间长度不符" % e["evidence_id"])

    # 5 评审状态复算
    for t in terms:
        if t["review_status"] != "verified_pair_in_material":
            continue
        ok = False
        for eid in t["evidence_ids"]:
            e = next((x for x in evidence if x["evidence_id"] == eid), None)
            if e and e["source_id"] in texts and paired(texts[e["source_id"]], t["zh"], t["en"]):
                ok = True
        if not ok:
            problems.append("%s 声称原文同句对照，但复算未在同一窗口内找到「%s」与「%s」"
                            % (t["term_id"], t["zh"], t["en"]))

    # 6 词形唯一
    keys = {}
    for t in terms:
        k = (norm_key(t["zh"]), norm_key(t["en"]))
        if k in keys:
            problems.append("词形重复：%s 与 %s" % (keys[k], t["term_id"]))
        keys[k] = t["term_id"]

    # 7 原因码
    allowed = {"quote_not_found", "source_missing", "source_not_declared", "keyword_only_occurrence",
               "no_material_definition", "missing_definition", "missing_boundary", "missing_en",
               "missing_zh", "duplicate_merged", "evidence_unverifiable", "no_source",
               "concept_mismatch", "abstract_only", "boundary_conflict", "pair_not_in_material"}
    for p in pend:
        if p["reason_code"] not in allowed:
            problems.append("待补证 %s 原因码不在契约内：%s" % (p["pending_id"], p["reason_code"]))
        if not p.get("next_step"):
            problems.append("待补证 %s 缺 next_step" % p["pending_id"])

    # 8 变更引用
    for c in changes:
        if c["term_id"] and c["term_id"] not in seen:
            # merge 的 term_id 必须是保留下来的条目
            problems.append("变更 %s 指向不存在的条目 %s" % (c["change_id"], c["term_id"]))

    # 9 小结数字可追踪
    blob = json.dumps({"terms": terms_doc, "pending": pend_doc, "sources": src_doc,
                       "evidence": ev_doc, "changes": chg_doc}, ensure_ascii=False)
    allowed_nums = set(re.findall(r"\d+(?:\.\d+)?", blob)) | {"2026"}
    bad = [n for n in re.findall(r"\d+(?:\.\d+)?", summary) if n not in allowed_nums]
    if bad:
        problems.append("小结含无法复算的数字：%s" % ", ".join(sorted(set(bad))))

    # 10 来源访问状态可复算
    for s in sources:
        if "access_status" not in s:
            problems.append("来源 %s 缺 access_status" % s.get("source_id"))
            continue
        if (s.get("access") or "full_text") != "full_text":
            expect = "unread"
        elif not s.get("path"):
            expect = "missing"
        elif s["source_id"] in texts:
            expect = "read"
        else:
            expect = "access_failed"
        if s["access_status"] != expect:
            problems.append("来源 %s 访问状态不符：记录 %s / 复算 %s"
                            % (s["source_id"], s["access_status"], expect))

    # 11 run-log
    for k in ("case_id", "mode", "inputs", "counts", "status", "network"):
        if k not in runlog:
            problems.append("run-log.json 缺字段 %s" % k)
    if runlog.get("network") is not False:
        problems.append("run-log.network 应为 false")

    return report(problems)


def report(problems) -> int:
    if not problems:
        print("problems: 0")
        return 0
    print("problems: %d" % len(problems))
    for p in problems:
        print(" - %s" % p)
    return 1


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.stderr.write(__doc__)
        sys.exit(1)
    sys.exit(main(sys.argv[1], sys.argv[2]))
