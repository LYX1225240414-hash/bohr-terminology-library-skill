# 术语库小结｜C03（maintain 模式）

- 领域：多孔材料的气体吸附与孔结构表征
- 子方向：气体吸附表征
- 表内条目：6 条；待补证：4 条；来源：3 条；证据：8 条；变更：6 条
- 评审状态 verified_pair_in_material：5 条
- 评审状态 verified_definition_only：1 条

## 条目

| ID | 中文 | 英文 | 证据 | 评审状态 |
|---|---|---|---|---|
| L01 | 吸附等温线 | adsorption isotherm | EVD-SRC-01-001 | verified_pair_in_material |
| L02 | 比表面积 | specific surface area | EVD-SRC-01-002 | verified_pair_in_material |
| L03 | 总孔容 | total pore volume | EVD-SRC-01-003 | verified_pair_in_material |
| L04 | 介孔 | mesopore | EVD-SRC-01-004, EVD-SRC-01-007 | verified_pair_in_material |
| L05 | 微孔 | micropore | EVD-SRC-01-005 | verified_pair_in_material |
| L06 | 孔径分布 | pore size distribution | EVD-SRC-01-006 | verified_definition_only |

## 待补证

| ID | 条目 | 原因码 | 下一步 |
|---|---|---|---|
| PND-C03-001 | 微孔 | boundary_conflict | 取得 IUPAC 原始文件后确认 2 nm / 50 nm 的开闭 |
| PND-C03-002 | 滞后环 | keyword_only_occurrence | 取得定义级原文（全文）后再新增，不得以摘要或关键词推定 |
| PND-C03-003 | 有序介孔碳的孔结构表征与气体吸附行为（示例期刊版条目） | abstract_only | 取得全文后复核引用页与数值 |
| PND-C03-004 | Pore structure characterization of ordered mesoporous carbon（预印本入口，同一论文） | abstract_only | 取得全文后复核引用页与数值 |

## 变更

- CHG-C03-001 confirm L03：核对后与原文一致，无需改值
- CHG-C03-002 merge L04：中孔与介孔是 mesopore 的两个中文表达，材料只出现「介孔」；保留 L04 为正式条目，中孔记为别名，避免同一概念两条 ID。
- CHG-C03-003 source_alias —：同一论文的不同入口（预印本/期刊版）按一条材料计，避免重复计数
- CHG-C03-004 revise L05：原文用「不大于/不超过」表述边界，旧值用「小于」，数值相同但开闭不同，按原文改
- CHG-C03-005 blocked —：材料内无定义句，按规则不得凭关键词新增；已进待补证表
- CHG-C03-006 confirm —：受访问限制的来源逐条登记为待补证，未编造引文

## 说明

- 来源去重：1 条入口并入同论文主条目，证据计数不受影响。
