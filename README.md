# BioInteract

**面向科学大模型的生物分子相互作用多层次高质量数据集**

科学文献整理、蛋白质与 RNA 亲和力预测、科研工具调用的配套代码。以已发表的 RNAffinityDB 为数据基础。新增贡献包括近期文献核验、指令构建、操作轨迹重建与两个独立的 Qwen3-8B 微调实验。

## 模型与评审材料

| 任务 | Hugging Face 适配器 | 本地评测目录 |
|---|---|---|
| 亲和力预测 | [BioInteract-Qwen3-8B-Affinity](https://huggingface.co/waitoumiu/BioInteract-Qwen3-8B-Affinity) | `models/affinity` |
| 科研工具调用 | [BioInteract-Qwen3-8B-Agent](https://huggingface.co/waitoumiu/BioInteract-Qwen3-8B-Agent) | `models/agent` |

分别搭配原始基座使用。下载权限由模型仓库单独管理。直接复核下方汇总结果无需下载模型。

## 两分钟离线演示

在代码根目录，用 Python 3.10 或更高版本运行。无需密钥、网络、真实数据或 GPU。

```bash
python3 tools/demo.py
python3 tests/check.py
python3 tools/benchmark.py
```

演示用合成 XML 验证关键词筛选、单位转换和错误引用拦截。测试脚本还会用模拟预测检查出图逻辑。真实数据与模拟样本的结果分开报告。

## 按报告查找代码

| 报告内容 | 代码入口 | 复核内容 |
|---|---|---|
| 01 文献及实验记录 | [全文筛选](literature/scripts/screen.py) · [细筛](api_test/screen_v2.py) · [人工核验导出](api_test/export17.py) | 全文索引、图表证据、候选记录 |
| 02 预测指令 | [构建](rnaffinity_sft_v1/build.py) · [重叠审计](tools/audit.py) | 点值筛选、同对聚合、划分 |
| 02 预测对照 | [零样本](qwen_eval_v1/eval.py) · [训练](qwen_lora_v1/train.py) · [测试](qwen_test_v1/run.py) · [出图](qwen_test_v1/charts.py) | 训练均值、原模型和适配器 |
| 03 科研工具轨迹 | [重建](scientific_agent_v1/build.py) · [工具和评分](scientific_agent_v1/engine.py) · [Notebook](scientific_agent_v1/demo.ipynb) | 调用参数、返回证据及错误引用 |
| 04 工具能力 | [训练与留出评测](scientific_agent_v1/train.py) · [报告](scientific_agent_v1/report.py) | 逐步生成、按论文划分和错误分析 |
| 05 复核路径 | [复现指南](docs/reproduce.md) · [适配器评测](tools/review.py) | 已有权重快速检查或从头训练 |

## 直接复核集群结果

[逐样本记录](docs/benchmark.json) 包含 214 对测试样本的真实值及两组输出、14 项工具任务的模型回复及判定、三轮验证指标。运行 `python3 tools/benchmark.py` 即可重算预测指标并汇总任务得分。复核工具调用的实际执行需另配数据和原始结果归档，详见验收说明。

## 实验摘要

以下为已完成实验的汇总值，重新运行会产生独立的输出文件。

| 214 对留出样本 | MAE | RMSE | Pearson | Spearman |
|---|---:|---:|---:|---:|
| 训练集均值 | 0.965 | 1.234 | — | — |
| Qwen3-8B | 7.492 | 7.610 | −0.079 | −0.078 |
| LoRA 第 3 轮 | 0.697 | 0.885 | 0.721 | 0.709 |

测试集无重复训练序列对，但 210 对与训练集共享来源论文。蛋白质和 RNA 均未见过的仅 3 对。

| 14 条留出任务 | 调用正确 | 答案正确 | 引用正确 | 严格完成 |
|---|---:|---:|---:|---:|
| Qwen3-8B | 11 | 4 | 0 | 0 |
| LoRA 第 2 轮 | 14 | 10 | 14 | 10 |

工具实验覆盖 4 篇留出论文，基于重建轨迹、固定模板和离线证据卡。12 条筛选任务使用弱监督标签。完整入库效率尚未测量。两项任务分别使用独立的适配器。

## 文件与权限

此代码仓库不含原始数据库、全文、附录、真实训练划分、模型权重、账户配置或集群结果。可单独提供配套数据给获授权的评审。代码保留数据来源名称用于溯源。模型基座为 [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B)。原始材料、第三方软件和权重分别适用其来源条款。仓库未指定额外开源许可。

## 评审入口

- [数据字典、贡献、质量与验收说明](docs/acceptance.md)
- [运行顺序与依赖](docs/reproduce.md)
- [发布检查](docs/release.md)

无 GPU 复核约数秒到一分钟。配套数据包在仓库根目录解压。真实逐样本结果使用独立集群归档，按验收说明重算。设计说明另附 PDF。
