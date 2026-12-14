---
name: bilingual-terminology-library
description: 为申报的科研领域建立可回查的中英术语库：每条术语必须带原文逐字引文与具体位置，按"原文同句对照"判定中英对应等级，无法证实的条目进入待补证表，支持旧表审计与按请求维护（保留稳定 ID 与修改前后值）。纯标准库、离线、可逐字节复现。
---

# 专业领域中英术语库建设 Skill

## 0. 范围

做：从给定材料建立中英术语表（建表）、核对已有旧表（审计）、在旧表上按请求补证与修订（维护）。
不做：联网检索、PDF/Word 解析、翻译整段文字、替作者下学术结论。材料没写的内容一律不补。

## 1. 运行位置与调用

平台把本 Skill 装到 `/skills/weekly-skill`，每个案例输入为 `/input/case.json`，最终机器可读结果写到 `/app/output/result.json`，工作目录 `/app/work`。

```bash
python3 /skills/weekly-skill/scripts/run_case.py /input/case.json          # 产物写 /app/output
python3 /skills/weekly-skill/scripts/run_case.py <case.json> --out <dir>   # 本地复跑
python3 /skills/weekly-skill/scripts/verify_outputs.py <out_dir> <case.json>  # 独立复核，期望 problems: 0
```

`run_case.py` 省略参数时依次尝试 `/input/case.json`、`./input.json`。退出码：`0` 完成，`2` 完成但有待补证或来源降级，`1` 失败（已落 `result.json` 说明原因）。

## 2. 输入契约

### 2.1 `case.json`

| 字段 | 类型 | 必填 | 含义 |
|---|---|---|---|
| `case_id` | string | 是 | 案例编号，逐字写入所有产物与 `result.json` |
| `mode` | string | 是 | `build` / `audit` / `maintain` |
| `domain` | string | 是 | 申报领域，写进术语表与小结 |
| `subfield` | string | 否 | 子方向，作为术语默认 `subfield` |
| `library_version` | int | 否 | 本次产物版本号，默认 1 |
| `scope_note` | string | 否 | 适用范围，写进小结 |
| `sources_file` | string | 是 | 来源清单，见 2.2 |
| `materials_dir` | string | 否 | 材料目录，仅作说明，实际以 `sources[].path` 为准 |
| `candidates_file` | string | build 必填 | 候选词条，见 2.3 |
| `existing_library` | string | audit/maintain 必填 | 旧表，见 2.4 |
| `existing_evidence` | string | audit/maintain 必填 | 旧表证据，见 2.5 |
| `change_requests` | string | maintain 必填 | 变更请求，见 2.6 |
| `output_dir` | string | 否 | 产物目录，`--out` 优先，其次本字段，再退 `/app/output` |

**路径解析规则**：任何相对路径都相对于"包含该路径字段的那个 JSON 文件"所在目录。因此 `sources_file` 写成 `../C01/sources.json` 时，`sources[].path` 相对 `../C01/` 解析。产物里 `sources[].declared_in` 记录该相对路径，复核脚本据此回原文。

### 2.2 `sources.json`

```json
{"sources": [{"source_id": "SRC-01", "kind": "self_authored_note|journal_article|preprint|book",
  "title": "", "year": 2026, "identifier": "", "language": "zh-Hans",
  "access": "full_text|abstract_only", "read_scope": "全文", "path": "materials/x.md",
  "sha256": "", "entry_group": "paper-2026-001", "note": ""}]}
```

- `path` 为空表示无本地文件（只拿到摘要级入口）：引用它的词条一律降级，不得据摘要定义术语。
- `entry_group` 相同表示同一篇论文的不同入口，按一条计；`source_alias` 变更会把次要入口记 `entry_alias_of`。
- 来源卡（阅读版）与 `sources.json` 是同一份材料的两面，**只按一条计**，不重复计数。

### 2.3 `candidates.json`（build）

```json
{"candidates": [{"zh": "", "en": "", "subfield": "", "definition": "",
  "usage_boundary": "", "aliases": [],
  "evidence": [{"source_id": "SRC-01", "kind": "definition|usage|occurrence", "quote": "原文逐字"}]}]}
```

`kind` 是硬约束：`definition` 给出定义句，`usage` 给出用法/单位/约束句，`occurrence` 只是词形出现。**只有 `definition` 或 `usage` 能支撑收录**；整条候选若只有 `occurrence`，进待补证（`keyword_only_occurrence`），不得据关键词出现推定义。

### 2.4 `existing_library.json`（audit/maintain）

```json
{"library_version": 1, "terms": [{"term_id": "L01", "zh": "", "en": "", "subfield": "",
  "definition": "", "usage_boundary": "", "aliases": [], "evidence_id": "E01"}]}
```

`term_id` 是稳定 ID：审计与维护全程保留，合并时保留 ID 较小者为正式条目，被合并者的 ID 记入 `merged_from`。

### 2.5 `existing_evidence.json`

```json
{"evidence": [{"evidence_id": "E01", "source_id": "SRC-01", "quote": "原文逐字"}]}
```

### 2.6 `change_requests.json`（maintain）

`requests[]` 的 `type` 只接受六类：

| type | 必填 | 行为 |
|---|---|---|
| `verify_pairing` | `term_id` | 用原文同句对照复核该条英文；原文给出不同英文则 `revise`，否则 `confirm` |
| `merge_duplicates` | `scope.zh`、可选 `target_term_id`、`justification` | 同形多条或同义表达合并，证据与别名并入，被合并条目移出正表 |
| `dedupe_sources` | — | 同一 `entry_group` 的多入口按一条计，记 `entry_alias_of` |
| `verify_numeric_boundary` | `term_id`、`target_boundary` | 比对边界开闭（小于 vs 不大于），不一致则 `revise` 并进待补证 |
| `add_term` | `candidate`（结构同 2.3） | 走与 build 相同的规则；材料无定义句则 `blocked` 并进待补证 |
| `check_access_limits` | — | 把 `access != full_text` 的来源逐条登记为待补证 |

## 3. 输出契约

固定 8 件产物，全部写在 `<output_dir>` 下。JSON 一律 `sort_keys=true`、`indent=2`、UTF-8、LF、末尾换行——同输入两次运行逐字节一致。

### 3.1 `terms.json`

| 字段 | 类型 | 含义 |
|---|---|---|
| `schema_version` | string | 契约版本 `1.0` |
| `case_id` / `domain` / `subfield` / `library_version` | string/int | 与输入一致 |
| `counts` | object | `terms`/`pending`/`sources`/`evidence`/`changes`/`issues` 六项计数，必须与数组长度一致 |
| `review_status_counts` | object | 按评审状态分组计数 |
| `terms[]` | array | 按 `term_id` 升序；每条见下表 |

`terms[]` 单条：

| 字段 | 类型 | 含义与判定 |
|---|---|---|
| `term_id` | string | 稳定 ID；build 为 `TRM-<case_id>-<4 位序号>`，audit/maintain 沿用旧表 ID |
| `zh` / `en` | string | 中文、英文表达，已去多余空白 |
| `subfield` | string | 子方向，缺省取 `case.subfield` |
| `definition` | string | 简要定义，**必须与证据原文一致或更短，不得外推** |
| `usage_boundary` | string | 使用边界（单位、适用条件、开闭口径、不可互比项） |
| `aliases` | array | 别名/同义表达，去重排序；被合并条目的中文自动进入此处 |
| `evidence_ids` | array | 指向 `evidence.json`，不得为空（`needs_external_source` 除外） |
| `status` | string | 恒为 `collected`：表示"整理者已收录"，不等于学术核验通过 |
| `review_status` | string | `verified_pair_in_material` / `verified_definition_only` / `needs_external_source` |
| `merged_from` | array | 被并入本条的旧 `term_id` |
| `origin` | string | `built` / `existing` |

**评审状态判定（可复算）**

- `verified_pair_in_material`：证据引文在原文命中，且同一句（±80 字符窗口）同时出现该条中文与英文。
- `verified_definition_only`：引文命中且含中文定义，但原文未在同一窗口给出英文对应——中英对应仍需外部核对。
- `needs_external_source`：无可用证据或证据无法回查，保留条目但不得据其下结论。

### 3.2 `pending.json`

`pending[]` 单条：`pending_id`（`PND-<case_id>-<3 位序号>`）、`kind`（`term`/`source`/`request`）、`zh`（或条目名）、`reason_code`、`reason`（人读说明）、`detail`、`observed_in`、`evidence_ids`、`next_step`、`status`（`open`）。

### 3.3 `sources.json`

`sources[]` 单条：`source_id`、`kind`、`title`、`year`、`identifier`、`language`、`access`、`access_status`、`read_scope`、`path`、`declared_in`、`sha256_declared`、`sha256_actual`、`resolved`、`entry_group`、`entry_alias_of`、`note`。`sha256_actual` 由本 Skill 现场计算，与声明值不等即视为来源被改动。

`access_status` 用题面口径四值，判定是机械的：

| `access_status` | 判定条件 | 后果 |
|---|---|---|
| `read` | 有本地文件、`access=full_text`、可读 | 可作为定义依据 |
| `unread` | 有来源条目但只有摘要级访问（`access=abstract_only`）或声明了未读范围 | 只登记，不据其定义术语 |
| `missing` | 未提供本地文件，也没有可用入口 | 记待补证，不外推 |
| `access_failed` | 声明了路径但文件不存在/不可读 | 记待补证，`status=partial` |

概念确实不对应单独记为 `concept_mismatch`（术语级原因码），与上面的来源访问状态分开记，避免把"访问不到"和"概念不同"混为一谈。

### 3.4 `evidence.json`

`evidence[]` 单条：`evidence_id`（`EVD-<source_id>-<3 位序号>`）、`source_id`、`quote`（原文逐字）、`locator`、`match`、`verified`、`term_ids`。
`locator` = `{path, line_start, line_end, char_start, char_end}`，由本 Skill 在原文中定位后写出；`match` 为 `verbatim`（逐字）或 `whitespace_normalized`（仅空白差异），后者的引文仍需人工确认标点。
条目未进正表时 `term_ids` 为空数组，关联只走 `pending.evidence_ids`。

### 3.5 `changes.json`

`changes[]` 单条：`change_id`（`CHG-<case_id>-<3 位序号>`）、`action`、`term_id`、`request_id`、`before`、`after`、`reason`。
`action` ∈ `add`/`merge`/`revise`/`confirm`/`blocked`/`source_alias`；`before` 保留修改前值，供回看与撤销；来源级变更 `term_id` 为空串。

### 3.6 `run-log.json`

`case_id`、`mode`、`tool`、`network`（恒 `false`）、`python`、`steps`、`inputs[]`（`{path, sha256}`）、`counts`、`status`、`unfinished`（待补证原因码去重列表）、`notes`。
运行与维护记录的口径：`inputs` 是本次实际读取的公开输入（含 SHA-256），**原始输出**即本次写出的 8 件产物（重跑只写新目录、不覆盖旧目录，便于逐字节比对），修改记录见 `changes.json`（`before`/`after`），执行条件见 `python`/`tool`/`network`/`steps`，未完成部分见 `unfinished`。
不含墙钟时间：耗时打印在终端，避免破坏逐字节可复现。

### 3.7 `summary.md`

标题 + 计数 + 评审状态分布 + 条目表（ID/中英/证据/状态）+ 待补证表 + 变更列表 + 说明。
文中每个数字都由产物 JSON 生成，并在写出前做一次回读对账：**小结里出现而产物中没有的数字，一律视为编数**，此时改写为只含计数的小结并把状态降为 `partial`。

### 3.8 `result.json`

| 字段 | 类型 | 含义 |
|---|---|---|
| `case_id` | string | 与 `case.json` 逐字一致 |
| `result` | object | `mode`、`domain`、`subfield`、`library_version`、`terms_count`、`pending_count`、`sources_count`、`evidence_count`、`changes_count`、`issues_count`、`review_status_counts`、`table[]`（`term_id/zh/en/subfield/review_status/evidence_ids`）、`pending[]`（`pending_id/zh/reason_code`）、`issues[]` |
| `evidence` | array | `{evidence_id, source_id, locator, match}` |
| `status` | string | `ok` 完成 / `partial` 有来源降级或阻塞 / `failed` 运行中断 |
| `uncertainties` | array | 未覆盖范围、降级原因、自编材料声明、待补证影响 |

`result` 内计数必须等于对应数组长度；`table` 是术语表的机器可读副本，评审不必再解析 `terms.json`。

## 4. 判定规则（编号即判定依据）

- **R1 引文字面命中**：`evidence.quote` 必须在声明来源中定位到；定位失败不得改写引文凑命中，只能进待补证。
- **R2 定义优先于词形**：只有 `definition`/`usage` 类证据可支撑收录（见 2.3）。
- **R3 中英对应只认原文同句**：原文未在同一窗口同时给出中英，则不得标 `verified_pair_in_material`。
- **R4 重复认定**：`norm_key`（NFKC、小写、去空白、去括号注释、去标点、统一连字符）相等即同形；同形合并保留 ID 较小者，证据与别名并入，不重复计数。
- **R5 同义不同形**：`norm_key` 不等的同义表达（如中孔/介孔），只有请求显式给出 `target_term_id` 且附理由时才合并，否则并列保留。
- **R6 边界以原文为准**：数值相同但开闭不同（`小于 2 nm` vs `不大于 2 nm`）视为不一致，按原文改写并进待补证。
- **R7 不得凑数**：`target_count` 只是目标，材料不足时宁可少于目标，多出的名额全部落在待补证，不得编造词条或引文。
- **R8 访问受限不外推**：`access=abstract_only` 的来源只能登记，不能作为定义依据。
- **R9 旧表稳定 ID**：审计与维护不得改写 `term_id`；修订只改字段值并保留 `before`。

## 5. 待补证原因码

| 代码 | 触发条件 |
|---|---|
| `quote_not_found` | 声明的引文在来源中找不到逐字命中 |
| `source_missing` | 来源声明了路径但文件不存在/不可读 |
| `source_not_declared` | 引用了 `sources.json` 未声明的来源编号 |
| `keyword_only_occurrence` | 只有词形出现，无定义/用法句 |
| `no_source` | 条目或候选没有任何来源记录 |
| `no_material_definition` | 材料内无定义句，需外部权威来源 |
| `missing_definition` / `missing_boundary` / `missing_en` / `missing_zh` | 字段缺失 |
| `duplicate_merged` | 已并入同形条目 |
| `evidence_unverifiable` | 旧表证据无法复现 |
| `concept_mismatch` | 原文同句给出的英文与条目不同 |
| `pair_not_in_material` | 只有中文侧定义，中英对应待核 |
| `boundary_conflict` | 边界开闭与原文不一致（已按原文改） |
| `abstract_only` | 仅摘要级访问 |

## 6. 异常处置

| 情形 | 处置 |
|---|---|
| 候选缺 zh/en/definition/boundary | 该条进待补证（对应 `missing_*`），其余条目照常产出 |
| 引文定位失败 | 进待补证 `quote_not_found`，不修改引文、不降级为"近似引用" |
| 来源文件不可读 | 相关引文全部记 `source_missing`；`status=partial`，`uncertainties` 写明条数 |
| `mode` 不在三种之内 | `status=failed`，`result.error` 写明；已完成的产物仍落盘 |
| `case.json` 不是合法 JSON | 写一份 `status=failed` 的 `result.json` 与 `summary.md`，退出码 1，不猜测内容 |
| 输出目录不可写 | 直接以非零退出码报错，不静默成功 |
| 小结数字无法对账 | 改写为只含计数的小结，`status=partial`，`uncertainties` 记录无法对账的数字 |

## 7. 资源与环境

- 运行时：Python 3.8+，**只用标准库**（`json`/`re`/`hashlib`/`unicodedata`/`pathlib`/`sys`/`os`/`traceback`）。
- 无第三方依赖、无网络、无外部渲染器、无随机数、无墙钟时间依赖。
- 实测：单案例 0.3 s（3 个示例案例 5–6 条术语、10 条证据量级）；平台 900 s 预算下冗余充足。
- 文件清单：`scripts/run_case.py`（入口）、`scripts/termlib.py`（内核）、`scripts/verify_outputs.py`（独立复核）、`example/public-task/cases/C01|C02|C03`（公开冻结任务）、`example/outputs/C01|C02|C03`（对应实跑产物）。

## 8. 最小示例

```bash
# C02 建表：6 条术语、3 条待补证、10 条证据
python3 scripts/run_case.py example/public-task/cases/C02/input.json --out /tmp/c02
# {"case_id": "C02", "mode": "build", "terms": 6, "pending": 3, "evidence": 10, "status": "ok"}

python3 scripts/verify_outputs.py /tmp/c02 example/public-task/cases/C02/input.json
# problems: 0
```

`/tmp/c02/result.json` 片段：

```json
{"case_id": "C02",
 "result": {"mode": "build", "terms_count": 6, "pending_count": 3, "evidence_count": 10,
            "table": [{"term_id": "TRM-C02-0004", "zh": "微孔", "en": "micropore",
                       "review_status": "verified_pair_in_material",
                       "evidence_ids": ["EVD-SRC-01-006", "EVD-SRC-01-007"]}]},
 "status": "ok",
 "uncertainties": ["来源 SRC-01 为自编流程验证材料，不构成学术出处。"]}
```

## 9. 已知限制

- 只处理纯文本材料；docx/pdf 需先由外部工具转成文本（本包不做，也不声称能做）。
- 中文分词与同义词识别依赖调用方给出的 `zh`/`aliases`；内核不做语义同义推断，只做词形归一（R5 因此要求请求显式给目标）。
- 一句里同时出现多个术语时，引文会重复引用同一句，证据计数按条目计，不按句去重。
- 术语的学术权威性不由本 Skill 保证：`read_scope` 与 `access` 决定证据强度，`verified_definition_only` 条目仍需外部权威来源核对。
