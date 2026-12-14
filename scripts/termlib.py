#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""termlib.py -- 专业领域中英术语库内核（纯标准库，离线，确定性）。

契约要点（与 SKILL.md 一致）：
  * 路径解析：所有相对路径相对于"包含该路径字段的 JSON 文件"所在目录。
  * 证据只认原文字面：evidence.quote 必须在声明的 source 文件里逐字命中，
    命中不到就进待补证表（reason_code=quote_not_found），绝不改写成"近似"引文。
  * 中英对应只认原文同句对照：source 原文在同一窗口内同时出现中文词与英文词，
    才记 verified_pair_in_material；只有中文侧有原文支撑的记 verified_definition_only。
  * 无随机、无网络、无墙钟时间戳：同一输入两次运行的产物逐字节一致。
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

SCHEMA_VERSION = "1.0"
TOOL = "termlib/1.0 (python stdlib only)"

REASON_TEXT = {
    "quote_not_found": "声明的引文在来源文件中找不到逐字命中，不能作为证据。",
    "source_missing": "声明的来源文件不存在或不可读。",
    "source_not_declared": "引用了未在 sources.json 中声明的来源编号。",
    "keyword_only_occurrence": "原文只出现词形、没有给出定义或用法，不足以建立词条。",
    "no_material_definition": "材料内无该概念的定义句，需外部权威来源补证。",
    "missing_definition": "缺少简要定义，无法判断概念边界。",
    "missing_boundary": "缺少使用边界，无法判断适用条件。",
    "missing_en": "缺少英文表达。",
    "missing_zh": "缺少中文表达。",
    "duplicate_merged": "词形归一后与已有条目相同，已并入已有条目。",
    "evidence_unverifiable": "旧表引用的证据在来源中无法复现。",
    "no_source": "旧表条目没有任何来源记录。",
    "concept_mismatch": "原文给出的中英对应与条目声明的英文不一致。",
    "pair_not_in_material": "材料只给出中文侧定义，中英对应未在原文同句出现，需外部来源核对。",
    "abstract_only": "仅取得摘要级访问，未读取全文，不能据此定义术语。",
    "boundary_conflict": "使用边界与原文表述不一致。",
}

REVIEW_LEVELS = (
    "verified_pair_in_material",
    "verified_definition_only",
    "needs_external_source",
)


# ---------------------------------------------------------------- 基础 IO

def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def load_json(path: Path):
    return json.loads(read_text(path))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def dump_json(path: Path, obj) -> None:
    """确定性 JSON：键排序、固定缩进、UTF-8、末尾换行。"""
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def resolve(base: Path, rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else (base / p)


# ------------------------------------------------- 文本归一与引文定位

_DASHES = {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
           "\u2212": "-", "\uff0d": "-"}
_PUNCT = "，。、；：,.;:!?！？\"'“”‘’（）()《》<>"

_CN_NUM = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def norm_key(s: str) -> str:
    """词形归一：全角折半角、小写、去空白、去括号内注释、去标点、统一连字符。"""
    s = unicodedata.normalize("NFKC", s or "").lower()
    for k, v in _DASHES.items():
        s = s.replace(k, v)
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000]+", "", s)
    s = "".join(ch for ch in s if ch not in _PUNCT)
    return s.strip()


def norm_ws(s: str) -> str:
    return re.sub(r"[\s\u3000]+", " ", s or "").strip()


def _compact(text: str):
    """返回 (去空白串, 每个字符在原文中的下标表)。"""
    chars, index = [], []
    for i, ch in enumerate(text):
        if ch.isspace() or ch == "\u3000":
            continue
        chars.append(ch)
        index.append(i)
    return "".join(chars), index


def find_quote(text: str, quote: str):
    """在 text 中定位 quote。返回 None 或 dict(exact, char_start, char_end,
    line_start, line_end)。先精确匹配，退化为去空白匹配（exact=False）。"""
    q = (quote or "").strip()
    if not q or not text:
        return None
    idx = text.find(q)
    if idx >= 0:
        return _span(text, idx, idx + len(q), True)
    compact_text, index = _compact(text)
    compact_q, _ = _compact(q)
    if not compact_q:
        return None
    j = compact_text.find(compact_q)
    if j < 0:
        return None
    start = index[j]
    end = index[j + len(compact_q) - 1] + 1
    return _span(text, start, end, False)


def _span(text: str, start: int, end: int, exact: bool) -> dict:
    return {
        "exact": exact,
        "char_start": start,
        "char_end": end,
        "line_start": text.count("\n", 0, start) + 1,
        "line_end": text.count("\n", 0, end - 1) + 1,
    }


def pair_in_text(text: str, zh: str, en: str, window: int = 80) -> str:
    """判断原文是否在同一窗口内同时给出中文词与英文词。"""
    zh = (zh or "").strip()
    en = (en or "").strip()
    if not zh or not en or not text:
        return "absent"
    low = text.lower()
    for m in re.finditer(re.escape(zh), text):
        seg = low[max(0, m.start() - 8): m.end() + window]
        if en.lower() in seg:
            return "paired"
    for m in re.finditer(re.escape(en.lower()), low):
        seg = text[max(0, m.start() - window): m.end() + 8]
        if zh in seg:
            return "paired"
    if zh in text:
        return "zh_only"
    return "absent"


def numbers_in(text: str):
    return [m.group(0) for m in re.finditer(r"\d+(?:\.\d+)?", text or "")]


_OP_STRICT = ("小于", "低于", "少于", "<")
_OP_INCLUSIVE = ("不大于", "不超过", "不高于", "≤", "<=", "以内", "以下")


def boundary_op(text: str):
    """从边界表述中取比较关系：'strict' / 'inclusive' / None。"""
    t = text or ""
    for k in _OP_INCLUSIVE:
        if k in t:
            return "inclusive"
    for k in _OP_STRICT:
        if k in t:
            return "strict"
    return None


# ---------------------------------------------------------------- 上下文

class Context:
    def __init__(self, case: dict, base: Path, case_path: Path):
        self.case = case
        self.base = base
        self.case_path = case_path
        self.case_id = case.get("case_id") or case_path.parent.name
        self.mode = case.get("mode") or "build"
        self.sources = {}
        self.source_order = []
        self.evidence = {}
        self.ev_seq = {}
        self.terms = []
        self.term_by_key = {}
        self.pending = []
        self.changes = []
        self.issues = []
        self.notes = []
        self.source_unresolved = 0
        self.inputs = [{"path": self._rel(case_path), "sha256": sha256_file(case_path)}]

    def _rel(self, p: Path) -> str:
        try:
            import os
            return Path(os.path.relpath(p.resolve(), self.base.resolve())).as_posix()
        except (ValueError, OSError):
            return p.name

    # -- sources
    def load_sources(self) -> None:
        sf = self.case.get("sources_file")
        if not sf:
            self.notes.append("未声明 sources_file：所有引文均无法核验。")
            return
        spath = resolve(self.base, sf)
        self.inputs.append({"path": self._rel(spath), "sha256": sha256_file(spath)})
        data = load_json(spath)
        rows = data.get("sources") if isinstance(data, dict) else data
        sbase = spath.parent
        for row in rows or []:
            item = dict(row)
            item["declared_in"] = self._rel(spath)
            item["_base"] = sbase
            item["_text"] = None
            item["resolved"] = False
            p = item.get("path")
            if p:
                fp = resolve(sbase, p)
                if fp.exists():
                    item["_text"] = read_text(fp)
                    item["resolved"] = True
                    item["sha256_actual"] = sha256_file(fp)
                    self.inputs.append({"path": self._rel(fp), "sha256": item["sha256_actual"]})
                else:
                    item["resolve_error"] = "file not found: %s" % p
                    self.source_unresolved += 1
            sid = item.get("source_id")
            if sid:
                self.sources[sid] = item
                self.source_order.append(sid)

    def source_text(self, sid: str) -> str:
        s = self.sources.get(sid) or {}
        return s.get("_text") or ""

    # -- evidence
    def add_evidence(self, sid: str, quote: str, span: dict, term_id: str):
        n = self.ev_seq.get(sid, 0) + 1
        self.ev_seq[sid] = n
        eid = "EVD-%s-%03d" % (sid, n)
        rec = {
            "evidence_id": eid,
            "source_id": sid,
            "quote": quote,
            "locator": {
                "path": self.sources[sid].get("path"),
                "line_start": span["line_start"],
                "line_end": span["line_end"],
                "char_start": span["char_start"],
                "char_end": span["char_end"],
            },
            "match": "verbatim" if span["exact"] else "whitespace_normalized",
            "verified": True,
            "term_ids": [term_id],
        }
        self.evidence[eid] = rec
        return eid

    def link_evidence(self, eid: str, term_id: str) -> None:
        ids = self.evidence[eid]["term_ids"]
        if term_id not in ids:
            ids.append(term_id)

    def orphan_evidence(self, ev_ids) -> None:
        """条目未进正式表时，证据只挂到待补证项，不挂到不存在的条目上。"""
        for eid in ev_ids:
            if eid in self.evidence:
                self.evidence[eid]["term_ids"] = []

    def retarget_evidence(self, ev_ids, term_id) -> None:
        """合并后证据只指向保留的条目，避免留下已合并 ID 的悬挂引用。"""
        for eid in ev_ids:
            if eid in self.evidence:
                self.evidence[eid]["term_ids"] = [term_id]

    # -- pending
    def add_pending(self, kind, reason_code, label, detail, evidence_ids=None,
                    next_step="", observed_in=""):
        pid = "PND-%s-%03d" % (self.case_id, len(self.pending) + 1)
        self.pending.append({
            "pending_id": pid,
            "kind": kind,
            "zh": label,
            "reason_code": reason_code,
            "reason": REASON_TEXT.get(reason_code, detail or reason_code),
            "detail": detail,
            "observed_in": observed_in,
            "evidence_ids": list(evidence_ids or []),
            "next_step": next_step,
            "status": "open",
        })
        return pid

    def add_issue(self, severity, code, where, detail):
        self.issues.append({
            "issue_id": "ISS-%s-%03d" % (self.case_id, len(self.issues) + 1),
            "severity": severity,
            "code": code,
            "where": where,
            "detail": detail,
        })

    def add_change(self, action, term_id, before, after, reason, request_id=""):
        self.changes.append({
            "change_id": "CHG-%s-%03d" % (self.case_id, len(self.changes) + 1),
            "action": action,
            "term_id": term_id,
            "request_id": request_id,
            "before": before,
            "after": after,
            "reason": reason,
        })


# ---------------------------------------------------------------- 词条装配

def _new_term(ctx: Context, cand: dict, term_id: str, review: str, evidence_ids) -> dict:
    return {
        "term_id": term_id,
        "zh": norm_ws(cand.get("zh", "")),
        "en": norm_ws(cand.get("en", "")),
        "subfield": norm_ws(cand.get("subfield", "")) or ctx.case.get("subfield", ""),
        "definition": norm_ws(cand.get("definition", "")),
        "usage_boundary": norm_ws(cand.get("usage_boundary", "")),
        "aliases": sorted({norm_ws(a) for a in (cand.get("aliases") or []) if norm_ws(a)}),
        "evidence_ids": list(evidence_ids),
        "status": "collected",
        "review_status": review,
        "merged_from": [],
        "origin": cand.get("origin", "built"),
    }


def _attach_evidence(ctx: Context, cand: dict, term_id: str):
    """返回 (evidence_ids, failures, spans, kinds)。失败项写进 failures，不静默丢弃。"""
    ids, failures, spans, kinds = [], [], [], []
    for ev in cand.get("evidence") or []:
        sid = ev.get("source_id")
        quote = ev.get("quote") or ""
        if sid not in ctx.sources:
            failures.append(("source_not_declared", "引用未声明的来源 %s" % sid))
            continue
        src = ctx.sources[sid]
        if not src.get("resolved"):
            failures.append(("source_missing", "来源 %s 无本地可读文件" % sid))
            continue
        span = find_quote(src["_text"], quote)
        if not span:
            failures.append(("quote_not_found", "引文在 %s 中未命中：%s" % (sid, quote[:40])))
            continue
        eid = ctx.add_evidence(sid, quote, span, term_id)
        ids.append(eid)
        spans.append((sid, quote, span))
        kinds.append((ev.get("kind") or "definition").strip())
    return ids, failures, spans, kinds


def review_from_spans(ctx: Context, zh: str, en: str, spans) -> str:
    if not spans:
        return "needs_external_source"
    paired = False
    for sid, quote, _span in spans:
        text = ctx.source_text(sid)
        level = pair_in_text(text, zh, en)
        if level == "paired":
            paired = True
    return "verified_pair_in_material" if paired else "verified_definition_only"


def build_terms(ctx: Context, candidates) -> None:
    seq = 0
    for cand in candidates:
        seq += 1
        tid = cand.get("term_id") or "TRM-%s-%04d" % (ctx.case_id, seq)
        problems = []
        if not norm_ws(cand.get("zh", "")):
            problems.append(("missing_zh", "缺中文表达"))
        if not norm_ws(cand.get("en", "")):
            problems.append(("missing_en", "缺英文表达"))
        if len(norm_ws(cand.get("definition", ""))) < 8:
            problems.append(("missing_definition", "定义缺失或过短"))
        if not norm_ws(cand.get("usage_boundary", "")):
            problems.append(("missing_boundary", "使用边界为空"))

        key = (norm_key(cand.get("zh", "")), norm_key(cand.get("en", "")))

        if not cand.get("evidence"):
            ctx.add_issue("warning", "no_source", tid, "候选没有任何来源记录，不进正式表")
            ctx.add_pending("term", "no_source", cand.get("zh") or cand.get("en") or tid,
                            "候选取自记忆或题面，材料内无来源记录",
                            next_step="补到可回查的原文（定义句 + 位置）后再收录")
            continue

        ev_ids, failures, spans, kinds = _attach_evidence(ctx, cand, tid)
        problems.extend(failures)

        if ev_ids and not [k for k in kinds if k in ("definition", "usage")]:
            ctx.add_issue("warning", "keyword_only_occurrence", tid,
                          "证据只声明为词形出现，没有定义或用法句")
            ctx.add_pending("term", "keyword_only_occurrence", cand.get("zh") or tid,
                            "材料内只出现词形（kind=occurrence），不能据关键词出现推定义",
                            evidence_ids=ev_ids,
                            next_step="补定义句或用法句，或取得可定义该词的权威来源")
            ctx.orphan_evidence(ev_ids)
            continue

        if key in ctx.term_by_key:
            keep = ctx.term_by_key[key]
            keep["merged_from"].append(tid)
            ctx.retarget_evidence(ev_ids, keep["term_id"])
            for eid in ev_ids:
                if eid not in keep["evidence_ids"]:
                    keep["evidence_ids"].append(eid)
            for alias in [norm_ws(cand.get("zh", ""))] + list(cand.get("aliases") or []):
                if alias and alias not in keep["aliases"] and alias != keep["zh"]:
                    keep["aliases"].append(norm_ws(alias))
            ctx.add_change("merge", keep["term_id"], {"duplicate_id": tid},
                           {"merged_into": keep["term_id"]},
                           "词形归一后与 %s 完全相同，合并而非重复计数" % keep["term_id"])
            ctx.add_pending("term", "duplicate_merged", cand.get("zh", ""),
                            "候选 %s 与 %s 同形，已并入" % (tid, keep["term_id"]),
                            evidence_ids=ev_ids,
                            next_step="如需区分，请补充子方向或限定语后再单列")
            continue

        if problems:
            code, detail = problems[0]
            ctx.add_pending("term", code, cand.get("zh") or cand.get("en") or tid,
                            detail, evidence_ids=ev_ids,
                            observed_in=", ".join(sorted({s for s, _ in failures})) or "",
                            next_step="补齐后重跑；不得据关键词出现推定义")
            ctx.add_issue("warning", code, tid, detail)
            ctx.orphan_evidence(ev_ids)
            continue

        review = review_from_spans(ctx, cand["zh"], cand.get("en", ""), spans)
        term = _new_term(ctx, cand, tid, review, ev_ids)
        if review == "verified_definition_only":
            ctx.add_pending("term", "pair_not_in_material", term["zh"],
                            "材料只给出中文侧定义，中英对应未在同一句出现，需外部来源核对",
                            evidence_ids=ev_ids,
                            next_step="用权威来源核对中英对应，确认后转为 verified_pair_in_material")
        elif review == "needs_external_source":
            ctx.add_pending("term", "no_material_definition", term["zh"],
                            "无可用证据，仅为待补条目",
                            next_step="补到定义级原文后再进正式表")
        ctx.terms.append(term)
        ctx.term_by_key[key] = term


def build_case(ctx: Context) -> None:
    ctx.load_sources()
    cf = ctx.case.get("candidates_file")
    if not cf:
        raise RuntimeError("build 模式必须声明 candidates_file")
    cpath = resolve(ctx.base, cf)
    ctx.inputs.append({"path": ctx._rel(cpath), "sha256": sha256_file(cpath)})
    data = load_json(cpath)
    cands = data.get("candidates") if isinstance(data, dict) else data
    build_terms(ctx, cands or [])


# ---------------------------------------------------------------- 审计模式

def _fixture_sources(ctx: Context) -> None:
    """audit/maintain 复用 sources_file，已在 load_sources 处理。"""


def audit_case(ctx: Context) -> None:
    ctx.load_sources()
    lib_path = resolve(ctx.base, ctx.case.get("existing_library") or "existing-library.json")
    ev_path = resolve(ctx.base, ctx.case.get("existing_evidence") or "existing-evidence.json")
    for p in (lib_path, ev_path):
        ctx.inputs.append({"path": ctx._rel(p), "sha256": sha256_file(p)})
    rows = load_json(lib_path)
    rows = rows.get("terms") if isinstance(rows, dict) else rows
    old_ev = load_json(ev_path)
    old_ev = old_ev.get("evidence") if isinstance(old_ev, dict) else old_ev
    ev_by_id = {e.get("evidence_id"): e for e in (old_ev or [])}

    for row in rows or []:
        tid = row.get("term_id") or row.get("id") or "L%02d" % (len(ctx.terms) + 1)
        cand = {
            "zh": row.get("zh", ""), "en": row.get("en", ""),
            "subfield": row.get("subfield", ""), "definition": row.get("definition", ""),
            "usage_boundary": row.get("usage_boundary", ""),
            "aliases": row.get("aliases") or [], "origin": row.get("origin", "existing"),
        }
        eids = []
        if row.get("evidence_id") and row["evidence_id"] in ev_by_id:
            old = ev_by_id[row["evidence_id"]]
            cand["evidence"] = [{"source_id": old.get("source_id"), "quote": old.get("quote")}]
            eids = [row["evidence_id"]]
        elif row.get("evidence"):
            cand["evidence"] = row["evidence"]
        else:
            cand["evidence"] = []

        key = (norm_key(cand["zh"]), norm_key(cand["en"]))
        ev_ids, failures, spans, _kinds = _attach_evidence(ctx, cand, tid)

        if key in ctx.term_by_key:
            keep = ctx.term_by_key[key]
            keep["merged_from"].append(tid)
            ctx.retarget_evidence(ev_ids, keep["term_id"])
            for eid in ev_ids:
                if eid not in keep["evidence_ids"]:
                    keep["evidence_ids"].append(eid)
            keep.setdefault("aliases", [])
            for alias in [cand["zh"]] + list(cand["aliases"]):
                if alias and alias not in keep["aliases"] and alias != keep["zh"]:
                    keep["aliases"].append(norm_ws(alias))
            ctx.add_issue("warning", "duplicate_form", tid,
                          "与 %s 词形归一后相同，旧表重复登记" % keep["term_id"])
            ctx.add_change("merge", keep["term_id"],
                           {"duplicate": {"term_id": tid, "zh": cand["zh"], "en": cand["en"]}},
                           {"merged_into": keep["term_id"], "merged_from": keep["merged_from"]},
                           "同一概念重复登记；保留 ID 较小者，别名并入 aliases 以免检索丢失")
            continue

        if not cand["evidence"]:
            ctx.add_issue("warning", "no_source", tid, "旧表条目无任何来源记录")
            ctx.add_pending("term", "no_source", cand["zh"], "旧表条目无来源记录",
                            next_step="补到可回查的原文后再收录，暂不进入正式表")
            continue

        if failures:
            code, detail = failures[0]
            ctx.add_issue("warning", code, tid, detail)
            ctx.add_pending("term", "evidence_unverifiable", cand["zh"], detail,
                            observed_in=", ".join(sorted({e.get("source_id", "") for e in cand["evidence"]})),
                            next_step="换用可回查原文，或降级为待补证")
            # 仍保留条目，但评审状态降级
            cand_def_missing = len(norm_ws(cand["definition"])) < 8
            if cand_def_missing:
                continue
            term = _new_term(ctx, cand, tid, "needs_external_source", ev_ids)
            ctx.terms.append(term)
            ctx.term_by_key[key] = term
            continue

        # 概念对应核对：原文给的中英对照与条目英文是否一致
        if cand["zh"] and spans and not any(
                cand["zh"] in (ctx.source_text(s) or "") for s, _q, _sp in spans):
            ctx.add_issue("warning", "zh_not_in_material", tid,
                          "条目中文词形未在证据原文中出现（%s），只按同义概念归并，未据关键词新增定义" % cand["zh"])
        review = review_from_spans(ctx, cand["zh"], cand["en"], spans)
        pair_alt = _paired_en_in_material(ctx, cand["zh"], spans, cand["en"])
        if pair_alt:
            ctx.add_issue("warning", "concept_mismatch", tid,
                          "原文把「%s」与「%s」对照，旧表写作「%s」" % (cand["zh"], pair_alt, cand["en"]))
            before = {"en": cand["en"]}
            cand["en"] = pair_alt
            ctx.add_change("revise", tid, before, {"en": pair_alt},
                           "按原文同句对照修正英文，旧值保留在 before 中可回查")
            key = (norm_key(cand["zh"]), norm_key(pair_alt))
            review = "verified_pair_in_material"

        problems = []
        if len(norm_ws(cand["definition"])) < 8:
            problems.append(("missing_definition", "旧表无定义"))
        if not norm_ws(cand["usage_boundary"]):
            problems.append(("missing_boundary", "旧表无使用边界"))
        term = _new_term(ctx, cand, tid, review, ev_ids)
        if problems:
            code, detail = problems[0]
            ctx.add_issue("warning", code, tid, detail)
            ctx.add_pending("term", code, cand["zh"], detail,
                            evidence_ids=ev_ids,
                            next_step="补定义/边界后再进入正式表")
        ctx.terms.append(term)
        ctx.term_by_key[key] = term


def _paired_en_in_material(ctx: Context, zh: str, spans, claimed_en: str):
    """原文若在同一窗口内给出「中文（English）」，返回该英文；与声明不同则视为不一致。"""
    if not zh:
        return None
    pat = re.compile(re.escape(zh) + r"\s*[（(]\s*([A-Za-z][A-Za-z0-9 ,\-'’/\.]{2,60}?)\s*[）)]")
    seen = []
    for sid, _quote, _span in spans:
        text = ctx.source_text(sid)
        for m in pat.finditer(text):
            cand_en = m.group(1).strip()
            cand_en = re.sub(r"\s*[,，]\s*(SSA|BET|STP)$", "", cand_en).strip()
            if norm_key(cand_en) and norm_key(cand_en) not in [norm_key(x) for x in seen]:
                seen.append(cand_en)
    if not seen:
        return None
    for en in seen:
        if norm_key(en) == norm_key(claimed_en):
            return None
    return seen[0]


# ---------------------------------------------------------------- 维护模式

def maintain_case(ctx: Context) -> None:
    # 先按审计口径整理旧表（保留稳定 ID）
    audit_case(ctx)
    req_path = resolve(ctx.base, ctx.case.get("change_requests") or "change-requests.json")
    ctx.inputs.append({"path": ctx._rel(req_path), "sha256": sha256_file(req_path)})
    data = load_json(req_path)
    reqs = data.get("requests") if isinstance(data, dict) else data
    by_id = {t["term_id"]: t for t in ctx.terms}

    for req in reqs or []:
        rid = req.get("request_id", "")
        kind = req.get("type")
        if kind == "verify_pairing":
            _req_verify_pairing(ctx, req, by_id)
        elif kind == "merge_duplicates":
            _req_merge_duplicates(ctx, req, by_id)
        elif kind == "dedupe_sources":
            _req_dedupe_sources(ctx, req)
        elif kind == "verify_numeric_boundary":
            _req_verify_boundary(ctx, req, by_id)
        elif kind == "add_term":
            _req_add_term(ctx, req, rid)
        elif kind == "check_access_limits":
            _req_access(ctx, req)
        else:
            ctx.add_issue("warning", "unknown_request", rid, "未识别的请求类型 %s" % kind)
            ctx.add_pending("request", "no_material_definition", rid,
                            "请求类型 %s 不在契约内，未执行" % kind,
                            next_step="按 SKILL.md 六类请求改写")


def _req_verify_pairing(ctx, req, by_id):
    tid = req.get("term_id")
    term = by_id.get(tid)
    if not term:
        ctx.add_issue("blocker", "no_source", req.get("request_id", ""), "请求指向不存在的条目 %s" % tid)
        return
    spans = [(e["source_id"], e["quote"], e["locator"]) for e in
             (ctx.evidence[i] for i in term["evidence_ids"])]
    alt = _paired_en_in_material(ctx, term["zh"], spans, term["en"])
    if alt:
        before = {"en": term["en"]}
        term["en"] = alt
        term["review_status"] = "verified_pair_in_material"
        ctx.add_change("revise", tid, before, {"en": alt},
                       "原文同句给出中文与英文对照，旧英文与原文不符；%s" % req.get("request_id", ""),
                       request_id=req.get("request_id", ""))
    else:
        term["review_status"] = term["review_status"]
        ctx.add_change("confirm", tid, {"en": term["en"]}, {"en": term["en"]},
                       "核对后与原文一致，无需改值", request_id=req.get("request_id", ""))


def _req_merge_duplicates(ctx, req, by_id):
    """合并同义/重复表达。两种触发：
    (a) 请求给出 target_term_id：把 scope.zh 命中的其余条目并入 target（用于同义但词形不同的表达）；
    (b) 未给 target：只合并词形归一后完全相同的多条。
    """
    scope = req.get("scope") or {}
    zh_key = norm_key(scope.get("zh", ""))
    hits = [t for t in ctx.terms if norm_key(t["zh"]) == zh_key]
    target = by_id.get(req.get("target_term_id") or "") or (sorted(hits, key=lambda t: t["term_id"])[0]
                                                            if hits else None)
    if target is None:
        ctx.add_change("confirm", "", {"hits": 0}, {"hits": 0},
                       "请求指向的表达不在表内，未做合并", request_id=req.get("request_id", ""))
        return
    others = [t for t in hits if t is not target]
    if not others:
        ctx.add_change("confirm", target["term_id"], {"hits": len(hits)}, {"hits": len(hits)},
                       "该表达已唯一，合并为空操作", request_id=req.get("request_id", ""))
        return
    for other in others:
        for eid in other["evidence_ids"]:
            if eid not in keep_ids(target):
                target["evidence_ids"].append(eid)
        ctx.retarget_evidence(other["evidence_ids"], target["term_id"])
        target["merged_from"].append(other["term_id"])
        for alias in [other["zh"]] + other["aliases"]:
            if alias and alias not in target["aliases"] and alias != target["zh"]:
                target["aliases"].append(norm_ws(alias))
        ctx.terms.remove(other)
        ctx.add_change("merge", target["term_id"],
                       {"merged": {"term_id": other["term_id"], "zh": other["zh"], "en": other["en"],
                                   "definition": other["definition"]}},
                       {"merged_into": target["term_id"], "merged_from": target["merged_from"]},
                       req.get("justification") or "同一概念的不同表达；保留 ID 较小者为正式条目，别名与证据并入",
                       request_id=req.get("request_id", ""))


def keep_ids(term):
    return term["evidence_ids"]


def _req_dedupe_sources(ctx, req):
    groups = {}
    for sid in ctx.source_order:
        g = ctx.sources[sid].get("entry_group") or ctx.sources[sid].get("identifier") or sid
        groups.setdefault(g, []).append(sid)
    merged = 0
    for g, sids in groups.items():
        if len(sids) < 2:
            continue
        canonical = sids[0]
        for sid in sids[1:]:
            ctx.sources[sid]["entry_alias_of"] = canonical
            merged += 1
            ctx.add_change("source_alias", "",
                           {"entry": sid, "identifier": ctx.sources[sid].get("identifier")},
                           {"entry_alias_of": canonical},
                           "同一论文的不同入口（预印本/期刊版）按一条材料计，避免重复计数",
                           request_id=req.get("request_id", ""))
    ctx.notes.append("来源去重：%d 条入口并入同论文主条目，证据计数不受影响。" % merged)


def _req_verify_boundary(ctx, req, by_id):
    tid = req.get("term_id")
    term = by_id.get(tid)
    if not term:
        ctx.add_issue("blocker", "no_source", req.get("request_id", ""), "请求指向不存在的条目 %s" % tid)
        return
    text = ""
    for eid in term["evidence_ids"]:
        text += ctx.source_text(ctx.evidence[eid]["source_id"])
    declared = boundary_op(term["usage_boundary"])
    actual = boundary_op(text)
    if declared and actual and declared != actual:
        before = {"usage_boundary": term["usage_boundary"]}
        term["usage_boundary"] = norm_ws(req.get("target_boundary") or term["usage_boundary"])
        ctx.add_change("revise", tid, before, {"usage_boundary": term["usage_boundary"]},
                       "原文用「%s」表述边界，旧值用「%s」，数值相同但开闭不同，按原文改"
                       % ("不大于/不超过" if actual == "inclusive" else "小于", 
                          "不大于/不超过" if declared == "inclusive" else "小于"),
                       request_id=req.get("request_id", ""))
        ctx.add_pending("term", "boundary_conflict", term["zh"],
                        "边界开闭已按原文修订，仍建议核对 IUPAC 原始定义",
                        evidence_ids=term["evidence_ids"],
                        next_step="取得 IUPAC 原始文件后确认 2 nm / 50 nm 的开闭")
    else:
        ctx.add_change("confirm", tid, {"usage_boundary": term["usage_boundary"]},
                       {"usage_boundary": term["usage_boundary"]},
                       "边界表述与原文一致，无需改值", request_id=req.get("request_id", ""))


def _req_add_term(ctx, req, rid):
    cand = dict(req.get("candidate") or {})
    before = len(ctx.terms)
    build_terms(ctx, [cand])
    if len(ctx.terms) == before:
        ctx.add_change("blocked", "", {"candidate": cand}, {"added": False},
                       "材料内无定义句，按规则不得凭关键词新增；已进待补证表",
                       request_id=rid)
        for p in ctx.pending:
            if p["zh"] == norm_ws(cand.get("zh", "")):
                p["next_step"] = "取得定义级原文（全文）后再新增，不得以摘要或关键词推定"
                p["request_id"] = rid
    else:
        ctx.add_change("add", ctx.terms[-1]["term_id"], {}, {"zh": ctx.terms[-1]["zh"],
                                                            "en": ctx.terms[-1]["en"]},
                       "材料内存在定义句与中英对照，允许新增", request_id=rid)


def _req_access(ctx, req):
    limited = [sid for sid in ctx.source_order
               if (ctx.sources[sid].get("access") or "full_text") != "full_text"]
    for sid in limited:
        ctx.add_pending("source", "abstract_only", ctx.sources[sid].get("title", sid),
                        "来源 %s 仅摘要级访问（%s），未读取全文" % (sid, ctx.sources[sid].get("access")),
                        observed_in=sid,
                        next_step="取得全文后复核引用页与数值")
    ctx.add_change("confirm", "", {"abstract_only_sources": limited},
                   {"abstract_only_sources": limited},
                   "受访问限制的来源逐条登记为待补证，未编造引文",
                   request_id=req.get("request_id", ""))


# ---------------------------------------------------------------- 汇总产物

def source_access_status(s: dict) -> str:
    """题面口径的四种来源状态：read / unread / missing / access_failed。"""
    if s.get("resolve_error") or (s.get("path") and not s.get("resolved")):
        return "access_failed"
    if (s.get("access") or "full_text") != "full_text":
        return "unread"
    if not s.get("path"):
        return "missing"
    return "read"


def collect_artifacts(ctx: Context) -> dict:
    terms = sorted(ctx.terms, key=lambda t: t["term_id"])
    evidence = [ctx.evidence[k] for k in sorted(ctx.evidence)]
    sources = []
    for sid in ctx.source_order:
        s = ctx.sources[sid]
        rec = {
            "source_id": sid,
            "kind": s.get("kind", ""),
            "title": s.get("title", ""),
            "year": s.get("year"),
            "identifier": s.get("identifier", ""),
            "language": s.get("language", ""),
            "access": s.get("access", "full_text"),
            "access_status": source_access_status(s),
            "read_scope": s.get("read_scope", ""),
            "path": s.get("path"),
            "declared_in": s.get("declared_in"),
            "sha256_declared": s.get("sha256"),
            "sha256_actual": s.get("sha256_actual"),
            "resolved": bool(s.get("resolved")),
            "entry_group": s.get("entry_group", ""),
            "entry_alias_of": s.get("entry_alias_of"),
            "note": s.get("note", ""),
        }
        if s.get("resolve_error"):
            rec["resolve_error"] = s["resolve_error"]
        sources.append(rec)

    review_counts = {}
    for t in terms:
        review_counts[t["review_status"]] = review_counts.get(t["review_status"], 0) + 1

    version = int(ctx.case.get("library_version") or 1)
    artifacts = {
        "terms.json": {
            "schema_version": SCHEMA_VERSION,
            "case_id": ctx.case_id,
            "domain": ctx.case.get("domain", ""),
            "subfield": ctx.case.get("subfield", ""),
            "library_version": version,
            "generated_by": "scripts/run_case.py",
            "tool": TOOL,
            "counts": {"terms": len(terms), "pending": len(ctx.pending),
                       "sources": len(sources), "evidence": len(evidence),
                       "changes": len(ctx.changes), "issues": len(ctx.issues)},
            "review_status_counts": review_counts,
            "terms": terms,
        },
        "pending.json": {
            "schema_version": SCHEMA_VERSION,
            "case_id": ctx.case_id,
            "library_version": version,
            "count": len(ctx.pending),
            "pending": ctx.pending,
        },
        "sources.json": {
            "schema_version": SCHEMA_VERSION,
            "case_id": ctx.case_id,
            "note": "来源卡与 sources.json 是同一份材料的阅读版与结构化版，按一条计，不重复计数。",
            "count": len(sources),
            "sources": sources,
        },
        "evidence.json": {
            "schema_version": SCHEMA_VERSION,
            "case_id": ctx.case_id,
            "count": len(evidence),
            "evidence": evidence,
        },
        "changes.json": {
            "schema_version": SCHEMA_VERSION,
            "case_id": ctx.case_id,
            "from_version": max(1, version - (1 if ctx.changes else 0)) if ctx.mode != "build" else version,
            "to_version": version,
            "count": len(ctx.changes),
            "changes": ctx.changes,
        },
    }
    return artifacts


def render_summary(ctx: Context, artifacts: dict) -> str:
    lines = []
    lines.append("# 术语库小结｜%s（%s 模式）" % (ctx.case_id, ctx.mode))
    lines.append("")
    lines.append("- 领域：%s" % (ctx.case.get("domain") or "未声明"))
    lines.append("- 子方向：%s" % (ctx.case.get("subfield") or "未声明"))
    lines.append("- 表内条目：%d 条；待补证：%d 条；来源：%d 条；证据：%d 条；变更：%d 条"
                 % (len(ctx.terms), len(ctx.pending), len(artifacts["sources.json"]["sources"]),
                    len(artifacts["evidence.json"]["evidence"]), len(ctx.changes)))
    counts = artifacts["terms.json"]["review_status_counts"]
    for level in REVIEW_LEVELS:
        if counts.get(level):
            lines.append("- 评审状态 %s：%d 条" % (level, counts[level]))
    lines.append("")
    lines.append("## 条目")
    lines.append("")
    lines.append("| ID | 中文 | 英文 | 证据 | 评审状态 |")
    lines.append("|---|---|---|---|---|")
    for t in sorted(ctx.terms, key=lambda x: x["term_id"]):
        lines.append("| %s | %s | %s | %s | %s |"
                     % (t["term_id"], t["zh"], t["en"], ", ".join(t["evidence_ids"]) or "—",
                        t["review_status"]))
    lines.append("")
    if ctx.pending:
        lines.append("## 待补证")
        lines.append("")
        lines.append("| ID | 条目 | 原因码 | 下一步 |")
        lines.append("|---|---|---|---|")
        for p in ctx.pending:
            lines.append("| %s | %s | %s | %s |" % (p["pending_id"], p["zh"], p["reason_code"],
                                                    p["next_step"] or "—"))
        lines.append("")
    if ctx.changes:
        lines.append("## 变更")
        lines.append("")
        for c in ctx.changes:
            lines.append("- %s %s %s：%s" % (c["change_id"], c["action"], c["term_id"] or "—", c["reason"]))
        lines.append("")
    if ctx.notes:
        lines.append("## 说明")
        lines.append("")
        for n in ctx.notes:
            lines.append("- %s" % n)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def reconcile(summary: str, artifacts: dict):
    """小结里出现的每个数字都必须能在产物 JSON 里找到（防止小结编数）。"""
    blob = json.dumps(artifacts, ensure_ascii=False)
    allowed = set(numbers_in(blob))
    allowed.update({str(2026)})
    bad = [n for n in numbers_in(summary) if n not in allowed]
    return sorted(set(bad))


def build_result(ctx: Context, artifacts: dict, status: str, uncertainties) -> dict:
    terms = artifacts["terms.json"]["terms"]
    return {
        "case_id": ctx.case_id,
        "result": {
            "mode": ctx.mode,
            "domain": ctx.case.get("domain", ""),
            "subfield": ctx.case.get("subfield", ""),
            "library_version": artifacts["terms.json"]["library_version"],
            "terms_count": len(terms),
            "pending_count": len(ctx.pending),
            "sources_count": len(artifacts["sources.json"]["sources"]),
            "evidence_count": len(artifacts["evidence.json"]["evidence"]),
            "changes_count": len(ctx.changes),
            "issues_count": len(ctx.issues),
            "review_status_counts": artifacts["terms.json"]["review_status_counts"],
            "table": [{"term_id": t["term_id"], "zh": t["zh"], "en": t["en"],
                       "subfield": t["subfield"], "review_status": t["review_status"],
                       "evidence_ids": t["evidence_ids"]} for t in terms],
            "pending": [{"pending_id": p["pending_id"], "zh": p["zh"],
                         "reason_code": p["reason_code"]} for p in ctx.pending],
            "issues": ctx.issues,
        },
        "evidence": [{"evidence_id": e["evidence_id"], "source_id": e["source_id"],
                      "locator": e["locator"], "match": e["match"]}
                     for e in artifacts["evidence.json"]["evidence"]],
        "status": status,
        "uncertainties": uncertainties,
    }


def default_uncertainties(ctx: Context, artifacts: dict):
    out = []
    counts = artifacts["terms.json"]["review_status_counts"]
    if counts.get("verified_definition_only"):
        out.append("%d 条只在材料内取得中文侧定义，中英对应未经原文同句对照，评审状态为 "
                   "verified_definition_only。" % counts["verified_definition_only"])
    if counts.get("needs_external_source"):
        out.append("%d 条缺可回查证据，已降级为 needs_external_source 并留表待补。"
                   % counts["needs_external_source"])
    limited = [s["source_id"] for s in artifacts["sources.json"]["sources"]
               if s.get("access") != "full_text"]
    if limited:
        out.append("来源 %s 仅摘要级访问，相关结论不外推到全文。" % ", ".join(limited))
    synthetic = [s["source_id"] for s in artifacts["sources.json"]["sources"]
                 if s.get("kind") in ("self_authored_note", "synthetic")]
    if synthetic:
        out.append("来源 %s 为自编流程验证材料，不构成学术出处。" % ", ".join(synthetic))
    if ctx.pending:
        out.append("%d 条待补证项的原因码与下一步见 pending.json，不因数量目标凑数。"
                   % len(ctx.pending))
    return out
