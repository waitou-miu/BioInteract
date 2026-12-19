# 发布前核对

仅从此独立目录发布。使用 git 检查暂存文件，尤其注意新增配置、笔记本输出、外部数据、模型、日志和 SSH 路径。

```bash
git status --short
git diff --cached --stat
python3 tools/release_check.py --index
```

检查器只报告可疑文件名，不显示匹配到的值。规则检查不能代替人工审查。无需将任何令牌提供给评审。若选择私有仓库，需在提交前为评审开通访问，并验证代码、配套数据及模型入口均可用。
