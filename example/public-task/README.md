# 公开冻结任务（本作品自建，运行前冻结）

本目录是"专业领域中英术语库建设"这一 Skill 的公开建表任务与复审样例，用于评审复跑 C01/C02/C03 三个环节。

## 领域与范围

- 领域：多孔材料的气体吸附与孔结构表征
- 子方向：气体吸附表征；孔结构
- 目标条数：6（C03 维护后 6）
- 明确不处理：化学吸附、催化活性位点、孔径反演算法实现、整段翻译

## 三个案例

| 案例 | 环节 | 输入 | 期望产物 |
|---|---|---|---|
| C01 | 旧表审计（成果评审） | `cases/C01/input.json`（7 行旧表：含重复表达、待核对中英对应、无来源旧笔记） | 整理后术语表 + 待补证表 + 逐项问题 + 修订依据 |
| C02 | 公开建表复跑 | `cases/C02/input.json`（领域范围、6 个概念主题、材料） | 新表 + 待补证 + 证据与位置 |
| C03 | 来源核查与更新验证 | `cases/C03/input.json`（v1 表 + 6 项变更请求） | v2 表 + changes.json（修改前后值、合并去向） |

## 材料性质（重要）

`cases/*/materials/reading-note-01.md` 是**本作品自编的流程验证材料**，用来检验取词、证据定位与状态判定，不引用任何具体文献，**不构成学术出处**。
`sources.json` 中的 `SRC-02`/`SRC-03` 是同一篇示例论文的期刊版与预印本入口，仅取得摘要级访问（`access=abstract_only`），没有随包分发全文，因此只登记为待补证，未被用来定义任何术语。

## 复跑

```bash
python3 scripts/run_case.py example/public-task/cases/C02/input.json --out /tmp/c02
python3 scripts/verify_outputs.py /tmp/c02 example/public-task/cases/C02/input.json   # 期望 problems: 0
```

`example/outputs/C0X/` 是本机实跑后原样保存的产物，可与复跑结果逐字节比对（同输入应完全一致）。
