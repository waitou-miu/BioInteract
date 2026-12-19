# 复现指南

所有命令从 BioInteract 根目录运行。Python 3.10+，保留默认断言检查。原始实验及两个衍生数据集分别管理。

## 用评审数据复核

把单独提供的 BioInteract-review-data.zip 解压到代码根目录，保留其中的相对路径。包内仅有衍生的指令、索引、轨迹和工具卡片。标准库即可执行。

```bash
python3 tests/check.py
python3 tools/audit.py
python3 scientific_agent_v1/demo.py
```

测试涵盖数据哈希、划分、训练掩码与模拟评分，并验证 60 条轨迹和 136 次工具调用。若使用 Notebook，切换到 scientific_agent_v1 目录打开 demo.ipynb。已有报告解压在项目 results 下即可显示对比图。回放示范通过不等于模型完成了任务。

## 从源表重建预测指令

先安装 requirements.txt。传入原始工作簿的路径，构建会覆盖本地同名衍生文件，建议在独立副本操作。

```bash
python3 -m pip install -r requirements.txt
python3 rnaffinity_sft_v1/build.py /path/to/RNAffinityDB_v1.0_20261004.xlsx
python3 rnaffinity_sft_v1/verify.py
```

原文件哈希见 ../rnaffinity_sft_v1/stats.json。按来源等元数据选取研究子集后，保留严格为正的数值，按序列对合并后取 pKd 中位数。训练、验证、测试分别为 1709、214、214 对。audit.jsonl 的行号从 1 起算。SHA256SUMS 对应本次参赛版本，换源后应另行版本化，避免沿用旧指标。

## 文献增量实验

这一部分复核既有批次，需要外部数据。下载依赖 curl 和网络，在本地 literature/20260523-20261217 下写入材料。按顺序运行以下脚本，确认各来源可用并符合使用范围。

```bash
for stage in download fulltext resolve supplement index_xml screen; do
  python3 "literature/scripts/$stage.py" || break
done
python3 api_test/screen_v2.py --check --all
```

论文窗口固定为 2026-05-23 至 2026-12-17。原批次有 682 篇 XML，关键词 V1 保留 64 篇。数据库更新、可用性和模型返回都可能变化。批次规模、论文编号、图号及抽查值已固定在脚本中，数量不符应核对输入。该流程并非通用自动抽取器。

如需调用百炼北京接口，在可信终端单独设置 DASHSCOPE_API_KEY 环境变量。不要将凭证写进文件、Notebook、命令历史或版本库。调用会发送选定文本或图片并产生费用。已有缓存可用 screen_v2.py --offline --all 仅复核细筛。以下部分为按需运行顺序。

```bash
python3 api_test/screen_v2.py --all
python3 api_test/review_v2.py
python3 literature/scripts/archive_si.py
python3 literature/scripts/si_probe.py
python3 literature/scripts/si_resume.py
python3 literature/scripts/si_catalog.py --final
python3 api_test/prep_trial.py
python3 api_test/trial_extract.py
python3 api_test/verify_trial.py
python3 api_test/batch17.py --prepare
python3 api_test/batch17.py --images
python3 api_test/batch17.py --refs
python3 api_test/batch17.py --run
unset DASHSCOPE_API_KEY
python3 api_test/export17.py
python3 scientific_agent_v1/build.py
python3 scientific_agent_v1/verify.py
```

17 篇取得附件，10 篇产生 48 条候选。export17.py 结合人工复核规则和原文补录，模型输出顺序改变可能触发校验失败。不要删除断言来强行导出。轨迹重建还需要 pilot、batch17 和筛选缓存。复核用数据包已提供构建后的轨迹，常规评审无需联网重跑文献阶段。

## 使用已有权重

使用 CUDA 版 PyTorch，原实验采用 2.9.1+cu128。安装 requirements-gpu.txt。将基座放在 models/Qwen3-8B，将两个适配器分别放入本地目录，均需 adapter_config.json 和 adapter_model.safetensors。下列命令使用单张支持 BF16 的 GPU，去掉 --all 可只测首条。输出文件须为新路径。

```bash
python3 tools/review.py affinity models/affinity --all --output results/affinity.json
python3 tools/review.py agent models/agent --all --output results/agent.json
```

单卡入口用于重评已选适配器。复现完整基线和图表使用下方原始多卡流程。

## 从头训练和评估

在兼容的 Slurm 集群上使用单节点 4 卡，准备 qwen_env 虚拟环境、数据及基座。脚本沿用 JUPITER 的 booster 分区、PyTorch/2.9.1 模块和 CPU 分配，其他系统先调整。将 SLURM_ACCOUNT 设为自己的有效计费账户。各作业不自动下载权重。

```bash
sbatch -A "$SLURM_ACCOUNT" qwen_eval_v1/zero.sbatch
sbatch -A "$SLURM_ACCOUNT" qwen_lora_v1/train.sbatch
sbatch -A "$SLURM_ACCOUNT" scientific_agent_v1/agent.sbatch
```

亲和力训练完成后，将 JOBID 换成该训练的作业号。

```bash
bash qwen_test_v1/submit.sh results/lora-JOBID
```

原报告采用验证选出的第 3 轮。测试脚本检查原划分哈希及所选轮次，新训练若选中不同轮次，请先另行登记结果，不要用测试集挑选权重。results/test-* 中含 metrics.json、预测明细和 report.html。工具任务按验证完成率等选择轮次并同时测试两个模型，输出在 results/agent-*。报告数据来自原集群实验，新训练不保证逐位一致。
