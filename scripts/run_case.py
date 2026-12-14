#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_case.py -- 术语库单案例入口。

用法：
    python3 scripts/run_case.py [case_input.json] [--out DIR]

  case_input.json 省略时依次尝试 /input/case.json、./input.json。
  --out 省略时用 case 里的 output_dir，再退化为 /app/output（存在时）或 ./out。

模式由 case 的 "mode" 字段决定：build（建表）/ audit（旧表审计）/ maintain（按请求维护）。
产物固定 8 件：terms.json、pending.json、sources.json、evidence.json、changes.json、
run-log.json、summary.md、result.json。
退出码：0 成功；2 部分完成（有待补证或降级）；1 失败（已尽量落盘 result.json）。
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import termlib as T  # noqa: E402

DEFAULT_INPUTS = ("/input/case.json", "./input.json")


def pick_input(argv):
    for a in argv:
        if not a.startswith("-"):
            return Path(a)
    for cand in DEFAULT_INPUTS:
        p = Path(cand)
        if p.exists():
            return p
    return None


def pick_out(argv, case):
    if "--out" in argv:
        i = argv.index("--out")
        if i + 1 < len(argv):
            return Path(argv[i + 1])
    if case.get("output_dir"):
        return Path(case["output_dir"])
    if Path("/app/output").exists():
        return Path("/app/output")
    return Path("out")


def main(argv) -> int:
    case_path = pick_input(argv)
    if case_path is None or not case_path.exists():
        sys.stderr.write("找不到案例输入：请传 case_input.json，或提供 /input/case.json\n")
        return 1
    try:
        case = T.load_json(case_path)
    except Exception as exc:  # 输入本身坏了：也要落一份可读的失败结果
        out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path("out")
        out.mkdir(parents=True, exist_ok=True)
        T.dump_json(out / "result.json", {
            "case_id": case_path.parent.name,
            "result": {"mode": None, "error": "case input 不是合法 JSON: %s" % exc},
            "evidence": [],
            "status": "failed",
            "uncertainties": ["案例输入无法解析，未做任何改写；请修正 input.json 后重跑。"],
        })
        (out / "summary.md").write_text("# 术语库小结\n\n案例输入无法解析，未产出术语表。\n",
                                        encoding="utf-8", newline="\n")
        sys.stderr.write("FAILED: %s\n" % exc)
        return 1
    out = pick_out(argv, case)
    out.mkdir(parents=True, exist_ok=True)

    ctx = T.Context(case, case_path.parent, case_path)
    steps = []
    status = "ok"
    try:
        if ctx.mode == "build":
            T.build_case(ctx)
            steps.append("build: 候选取词/证据定位/去重/状态判定")
        elif ctx.mode == "audit":
            T.audit_case(ctx)
            steps.append("audit: 旧表逐行复核/重复合并/对应核对")
        elif ctx.mode == "maintain":
            T.maintain_case(ctx)
            steps.append("maintain: 先审计再按 change-requests 执行六类请求")
        else:
            raise RuntimeError("未知 mode=%s（只支持 build/audit/maintain）" % ctx.mode)
    except Exception as exc:  # 异常处置：落盘可读的失败结果，不静默退出
        status = "failed"
        ctx.notes.append("运行中断：%s" % exc)
        artifacts = T.collect_artifacts(ctx)
        result = {
            "case_id": ctx.case_id,
            "result": {"mode": ctx.mode, "error": str(exc)},
            "evidence": [],
            "status": "failed",
            "uncertainties": ["运行中断于 %s，已保留已完成部分，未产出完整表。" % ctx.mode],
        }
        _write_all(out, artifacts, result, ctx, steps, status, [],
                   "# 术语库小结｜%s（%s 模式）\n\n运行中断，未产出完整表。\n" % (ctx.case_id, ctx.mode))
        sys.stderr.write("FAILED: %s\n%s" % (exc, traceback.format_exc()))
        return 1

    artifacts = T.collect_artifacts(ctx)
    summary = T.render_summary(ctx, artifacts)
    bad = T.reconcile(summary, artifacts)
    uncertainties = T.default_uncertainties(ctx, artifacts)
    if bad:
        status = "partial"
        uncertainties.append("小结中出现无法在产物内复算的数字 %s，已改写为只含计数的小结。"
                             % ", ".join(bad))
        lines = ["# 术语库小结｜%s（%s 模式）" % (ctx.case_id, ctx.mode), ""]
        lines.append("- 表内条目：%d 条；待补证：%d 条；来源：%d 条；证据：%d 条"
                     % (len(ctx.terms), len(ctx.pending),
                        len(artifacts["sources.json"]["sources"]),
                        len(artifacts["evidence.json"]["evidence"])))
        summary = "\n".join(lines) + "\n"

    blockers = [i for i in ctx.issues if i["severity"] == "blocker"]
    if blockers or getattr(ctx, "source_unresolved", 0):
        if status == "ok":
            status = "partial"
    if getattr(ctx, "source_unresolved", 0):
        uncertainties.append("%d 条来源声明了本地路径但文件不可读，相关引文全部降级为待补证。"
                             % ctx.source_unresolved)
    if blockers:
        uncertainties.append("%d 项阻塞问题（见 result.json 的 issues），相关条目已降级或进待补证表。"
                             % len(blockers))

    result = T.build_result(ctx, artifacts, status, uncertainties)
    _write_all(out, artifacts, result, ctx, steps, status, list(uncertainties), summary)

    counts = {
        "case_id": ctx.case_id,
        "mode": ctx.mode,
        "terms": len(ctx.terms),
        "pending": len(ctx.pending),
        "evidence": len(artifacts["evidence.json"]["evidence"]),
        "sources": len(artifacts["sources.json"]["sources"]),
        "changes": len(ctx.changes),
        "status": status,
        "out": str(out),
    }
    print(json.dumps(counts, ensure_ascii=False))
    return 0 if status == "ok" else 2


def _write_all(out: Path, artifacts: dict, result: dict, ctx, steps, status, uncertainties, summary):
    for name, obj in artifacts.items():
        T.dump_json(out / name, obj)
    T.dump_json(out / "result.json", result)
    (out / "summary.md").write_text(summary, encoding="utf-8", newline="\n")
    run_log = {
        "schema_version": T.SCHEMA_VERSION,
        "case_id": ctx.case_id,
        "mode": ctx.mode,
        "tool": T.TOOL,
        "network": False,
        "python": "3.13" if sys.version_info[:2] >= (3, 13) else "%d.%d" % sys.version_info[:2],
        "steps": steps,
        "inputs": sorted(ctx.inputs, key=lambda x: x["path"]),
        "counts": {
            "terms": len(ctx.terms), "pending": len(ctx.pending),
            "evidence": len(artifacts["evidence.json"]["evidence"]),
            "sources": len(artifacts["sources.json"]["sources"]),
            "changes": len(ctx.changes), "issues": len(ctx.issues),
        },
        "status": status,
        "unfinished": sorted({p["reason_code"] for p in ctx.pending}),
        "notes": ctx.notes + ["产物不含墙钟时间，保证同输入逐字节可复现；耗时打印在终端。"],
    }
    T.dump_json(out / "run-log.json", run_log)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
