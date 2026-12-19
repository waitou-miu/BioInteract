# 验收索引与数据说明 · v1

## 交付边界与新增贡献

| 属性 | 内容 | 样本定位与证据 |
|---|---|---|
| 既有成果 | RNAffinityDB v1.0，10,016 条记录，1,055 个 PMID | 来源 DB1，原表未随代码发布 |
| 加工 | XML 检索、关键词预筛、模型细筛及图表核对 | literature/scripts、api_test、review/batches.jsonl |
| 新构建 | 2,137 个蛋白质与 RNA 序列组合的预测指令 | rnaffinity_sft_v1/data，按 pair_sha256 回查 audit.jsonl |
| 新构建 | 60 条科研助手轨迹和可回放工具 | scientific_agent_v1/data，按 PMID 和任务类别构成的 id 回查 |
| 新构建 | 两个独立适配器的训练、留出评测、报告及逐样本复核代码 | qwen_lora_v1、qwen_test_v1、scientific_agent_v1、tools/recheck.py |

本次提交的主要数据单位是序列对和任务轨迹。两者统计单位不同，不宜相加作为独立实验样本数。48 条候选仅作增量案例，暂不归入正式版本。

## 场景和规范

科研人员整理文献时，同名探针、测量上下界和条件差异常使直接摘录产生错误。预测指令面向训练与定量评测，操作轨迹面向给定材料的决策和引用评测。二者使用不同的输入，均不能替代原始实验证据。

- 指令 JSONL 每行一个对象。instruction、input、output 均为字符串。input 含两行标准单字母序列，output 为保留两位小数的 pKd。去空格、转大写，蛋白仅接受 20 种标准字符，RNA 仅接受 ACGU。只接收正的点值，将 Kd 从 nM 转为 pKd 后按序列对取中位数。缺失、上下界、近似值和未检测到结合不作零值填充。
- audit.jsonl 的 split 是划分名，line 为从 1 开始的整数行号，pair_sha256 为序列对标识，source_rows 与 pmids 为原表行号及文献标识列表，n 为测量数，pKd_span 为极差，两个 length 字段为字符数。一个序列对可涉及多条测量和多篇论文。
- 轨迹 JSONL 的 id、pmid、doi、kind、origin 为字符串，tools 是工具规范数组，messages 为多轮消息数组。系统和用户文本在前，助手调用与返回交替，末条 content 为序列化答案。调用含函数名与参数对象，工具按当前论文的 cards.json 返回证据。答案含 answer 对象及按序排列的 evidence 字符串数组。无依据的字段留空或返回 hold，禁止自行填补。
- screen 取 include、exclude 或 review。normalize 输出 kd_nm 数值和 apparent 布尔值。uncertainty 区分 SD、SEM、传播误差和未报告类型，仅明确 SD 时 use_as_sd 为真。reconcile 取 hold、correct 或 split。reference 核验母体编号、物种、长度与构建体可否确认。audit 同时判定数值、误差和处置动作。

## 来源、批次与缺失规则

复现包中的 review/sources.jsonl 有 715 个来源条目，包括 1 份基础版本、682 篇 XML、17 个附件、6 幅正文图和 9 个 UniProt 快照。字段 id、source、method、time_utc、version、sha256、terms、scope 分别表示来源编号、链接或文件名、获取方式、时间、版本、校验值、许可线索、本次用途。注明 mtime 的时间为本地文件时间，不等同于已核实的下载时间。缺少上游版号时以本地文件哈希固定版本。DOI、PMID 和 UniProt 编号用于回查。原表逐样本 PMID 见 samples.jsonl 或 audit.jsonl。

review/batches.jsonl 前 64 行是 Qwen3.5-27B 文本细筛，后 48 行对应已保留候选。batch、source、model、request_sha256、time_utc 用于关联输入和输出。人工补录没有模型请求，相关字段为 null。generated_length 和 reviewed_length 是初次提取与核对后的 RNA 长度，null 表示缺失或未识别。第 49 行候选由 30 nt 修正为 56 nt。筛选、试跑与批量提示词及调用配置分别见 screen_v2.py、trial_extract.py 和 batch17.py。实验使用温度 0，关闭思考。重建轨迹中有 12 项沿用模型筛选摘要和弱标签。人工选择重点图表、证据解释和参考条目映射不保证自动复现。

review/samples.jsonl 列出所有训练、验证与测试标识。按 task 和 split 筛选，预测记录通过 line 对照逐条输出，工具记录通过 id 关联。原文仅作研究和出处核验，未随包发送。XML 的许可线索包括 360 篇 BY、319 篇 BY-NC 和 3 篇仅检索到文本挖掘声明。附图与补充材料按具体来源核查。元数据标注不构成再分发授权，基础库、衍生数据和模型的实际交付范围仍需权利人核定。

## 质量检查与已知不足

| 检查范围 | 方法与结果 |
|---|---|
| 全文筛选 | 682 篇预筛保留 64 篇。复核后 20 篇保留、12 篇待定、32 篇排除。未建立全量金标准，不能据此推算召回率。 |
| 增量候选 | 17 篇有附件，10 篇产生 48 条候选。36 条有 RNA 序列，30 条有蛋白序列，25 条两者都有。参考映射不等于完整实验构建体。 |
| 指令质量 | 2,319 条合格点值聚合为 2,137 对。125 对有重复测量，28 对跨度超过 1 pKd。哈希与集合比对证实跨划分相同对为 0。 |
| 工具轨迹 | 重放 60 条共 136 次调用，核对返回值、错误引用及非法参数拦截，三组没有相同 PMID。回放成功仅表示内部一致。 |

## 实验核验

三个预测划分依次为 1,709、214、214。工具划分为 38、8、14。两项实验均为 Qwen3-8B、BF16、秩 16、alpha 32、dropout 0.05、学习率 0.0001，分别训练三轮。预测有效批量 16，工具任务 8。前者按验证 MAE 选第 3 轮，后者按严格完成率等选第 2 轮。指标见 README。MAE 为绝对误差均值，RMSE 为平方误差均值的平方根，Pearson 衡量线性相关，Spearman 对并列值取平均秩。原实验 214 条均输出有效数值。工具完成要求调用、答案、证据引用及结构同时正确，分母为所有任务。微调后失败的 4 项包括两条综合审核、一条文献筛选和一条冲突判定。测试仅 4 篇，不能据此估计真实入库增益。

若另有原始集群输出，可直接运行以下命令。脚本只读归档内指定成员，核对真实标签、输出解析及任务回放。代码包提供精简的逐条输出与判定。使用原始归档和配套数据可重新执行判分。

```bash
python3 tools/recheck.py results/test-*.tar.gz results/agent-*.tar.gz
```

预测归档含两份 *-predictions.jsonl 与 metrics.json。工具归档含 zero-test、lora-test 下的 predictions.jsonl 与 summary.json。任务运行时间预估按计算资源分档，标准库离线复核通常为数秒到一分钟，训练和测试需单节点 4 张 GH200。训练作业各预留 2 小时，预测基线与测试分别预留 20 和 40 分钟。以上是调度上限，不含排队时间，未当作实测耗时。
也支持直接读取合并包，运行 `python3 tools/recheck.py BioInteract-results.tar.gz`。
