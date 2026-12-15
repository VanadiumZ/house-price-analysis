# 双方 LaTeX 报告构建记录（2026-11-25）

用户要求将双方分别写成完整 TeX 并渲染 PDF 初审。本轮只生成稿件、科学图和排版，不改变研究分组、主样本、模型、门槛或原始数据。

## 稿件范围与来源

生成器为 `scripts/build_debate_tex.py`。成员 A 围绕价值、沟通与价格边界组织论证；成员 B 检验清洁、入住、准确度、低分和预算优势。双方均独立包含共同方法、来源审计、bootstrap、遗漏混杂、开放程度、跨城文本、四城文献案例、预测与选择情景、反证和局限。

主结构化运行采用 `5756c6c846da46642f21`；补充结果来自 `reports/supplement/`，房东权重敏感性来自 `reports/rigorous_review/sensitivity.csv`。所有新稿表格与核心评分图均从已执行 CSV 生成，不重抄旧报告数值。原报告与数据保持不变。输入文件、源稿与图表哈希在 `reports/latex/` 的清单中。

## 编译环境与实际操作

PATH 中没有 XeLaTeX、LuaLaTeX、latexmk 或 Tectonic。核查官方安装文档后尝试查询官方 GitHub 发布信息，但网络 TLS 连接失败；没有关闭证书验证或改用在线文稿上传服务。随后发现已有本地 `/tmp/tectonic` 0.15.0 和标准宏包缓存，复制缓存至 `/tmp/airbnb-tex-cache`，完全离线编译。

初次中文试编译发现缓存只包含部分字号/字体文件。采用标准 `ctexart`、11pt、Fandol，明确拉丁字体和数学字号，复用缓存中已存在的字体。正式稿首轮还发现日文资料题名的个别缺字，以及中文路径被等宽字体处理的问题；题名改为明确标注的中文译名、路径改为可正确排版的中文文本。两份仍保留原文链接。此后没有缺字、未定义引用和溢出。

```bash
MPLCONFIGDIR=/tmp/airbnb-mpl .venv/bin/python scripts/build_debate_tex.py
# 分别在 reports/latex/member_A 与 member_B 目录：
XDG_CACHE_HOME=/tmp/airbnb-tex-cache /tmp/tectonic --only-cached \
  --keep-logs --keep-intermediates report_A.tex
XDG_CACHE_HOME=/tmp/airbnb-tex-cache /tmp/tectonic --only-cached \
  --keep-logs --keep-intermediates report_B.tex
# 项目根目录；复用已有 PyMuPDF 工具环境：
PYTHONPATH=/tmp/lab07-pdf-tools .venv/bin/python scripts/check_debate_pdf.py
.venv/bin/ruff check scripts/build_debate_tex.py scripts/check_debate_pdf.py
git diff --check
```

排版使用可点击目录、页码、参考文献链接、三线表与来源注释。把很小的 q 显示为 `<0.0001`，避免误写为零。分页修改解决了目录和少量尾句独占页的问题；表格和图保持在相关正文附近。两份由真实 TeX 引擎编译，非网页截图或伪装 PDF。

## 验收范围

`scripts/check_debate_pdf.py` 校验输入哈希、源稿哈希、四城主价格的点估计与区间共每份 12 个数值、重要样本数和限制文字、PDF 书签/外链、页内文字边界、空页、缺字、未定义引用和 LaTeX 溢出。生成全页缩略图进行视觉审查，并保留代表页预览。完整 PDF 文字可选择与搜索。

本轮未修改分析模块，未重跑已经通过的 43 项研究测试；报告脚本 lint、数值与版面检查实际运行。稿件中的统计结论继续依赖此前通过的主流水线 149 产物重算及补充实验审计，未夸大为重新执行全部研究。

## 交付

输出目录：`reports/latex/member_A/`、`reports/latex/member_B/`；每份 `.tex` 可配同目录 `figures/` 独立编译。源码包仅包含稿件、图、编译说明和清单，不含 raw 数据、评论文本、模型权重或身份映射。具体最终页数与文件 SHA256 见 `reports/latex/pdf_qa.json` 和 `delivery_manifest.json`。

最终验收：A、B 各 17 页；分别 31 / 32 个目录书签，每份 13 个参考资料外链；每份核对 12 个主价格数值。缺字 0、溢出 0，编译退出 0，脚本 lint 和 diff 检查通过。完整页面缩略图已查看。源码及 PDF 合集经过 ZIP 完整性和逐文件 SHA256 检查，归档哈希见 `reports/latex/package.sha256`。
