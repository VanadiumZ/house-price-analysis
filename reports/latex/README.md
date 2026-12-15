# 双方完整 LaTeX 初审报告

- [成员 A PDF](member_A/report_A.pdf) · [成员 A TeX](member_A/report_A.tex)：单房源经营者的价值与沟通优势。
- [成员 B PDF](member_B/report_B.pdf) · [成员 B TeX](member_B/report_B.tex)：规模化经营的预算优势与标准化服务假说检验。
- [全部 TeX 与插图源码包](Airbnb_debate_TeX.zip)。不包含原始数据、私有文本或身份映射。

两份都是独立可读的中文报告，包含封面、摘要、目录、方法、结果、反证、稳健性、文本、城市案例、预测与选择情景、局限、13 项参考资料和来源哈希附录。表格从冻结 CSV 自动生成。核心评分图为矢量 PDF；地域图沿用已核验的统计图。

## 仅重新编译排版

在相应的 `member_A` 或 `member_B` 目录中运行，例如：

```bash
tectonic --keep-logs report_A.tex
# 或使用安装了 ctex/Fandol 的 TeX Live：
xelatex -interaction=nonstopmode -halt-on-error report_A.tex
xelatex -interaction=nonstopmode -halt-on-error report_A.tex
```

参考文献内嵌在 `.tex`，无需 BibTeX；保留同目录的 `figures/`。源码包可独立编译，无需访问项目数据。编译器可能需要首次获取标准 TeX 宏包和字体；原始数据不会上传到在线排版服务。

## 从研究产物重新生成稿件

在完整项目根目录、已存在已核验运行 `5756c6c846da46642f21` 和补充实验产物的前提下：

```bash
MPLCONFIGDIR=/tmp/airbnb-mpl .venv/bin/python scripts/build_debate_tex.py
```

该操作重建两份 `.tex` 和图，不重新拟合模型。手工改稿前应复制另存审阅版本，避免被生成器覆盖。

`source_manifest.json` 记录输入和源稿哈希；`pdf_qa.json` 记录页数、书签、链接、数值抽检、缺字及溢出检查；`delivery_manifest.json` 记录最终文件及编译工具哈希。完整研究测试和统计核验见项目原有补充实验执行记录。

报告为 2026-11-25 初审版 v1.0。独立人工标注与真正未来快照验证仍未完成；两份报告均保留这一限制，不把排版完成视为新增实证验证。
