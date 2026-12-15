"""Generate two self-contained review manuscripts from frozen, executed aggregates."""
import json
import shutil
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use('Agg')
import matplotlib.pyplot as plt

from airbnbstudy.ingest import file_sha256

ROOT = Path(__file__).resolve().parents[1]
RUN = '5756c6c846da46642f21'
BASE = ROOT / 'reports/runs' / RUN
SUP = ROOT / 'reports/supplement'
OUT = ROOT / 'reports/latex'
CITIES = ['london', 'sydney', 'bangkok', 'tokyo']
CN = dict(london='伦敦', sydney='悉尼', bangkok='曼谷', tokyo='东京')
LABEL = dict(price_local='挂牌价', review_scores_rating='总体', review_scores_value='价值',
             review_scores_communication='沟通', review_scores_cleanliness='清洁',
             review_scores_checkin='入住', review_scores_accuracy='准确度')
INPUTS = {}


def read(path):
    INPUTS[str(path.relative_to(ROOT))] = file_sha256(path)
    return pd.read_csv(path)


def esc(value):
    value = str(value)
    mapping = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$',
               '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}',
               '^': r'\textasciicircum{}', '≥': r'$\geq$', '≤': r'$\leq$'}
    return ''.join(mapping.get(c, c) for c in value)


def number(x, digits=3, signed=False):
    if pd.isna(x):
        return '—'
    return format(x, f'+.{digits}f' if signed else f'.{digits}f')


def effect(row, digits=3):
    if row.status != 'ok':
        return '门槛失败'
    return (f'{number(row.display_coef_P, digits, True)} '
            f'[{number(row.display_ci_low, digits, True)}, {number(row.display_ci_high, digits, True)}]')


def qvalue(value):
    if pd.isna(value):
        return '—'
    return '<0.0001' if value < .0001 else number(value, 4)


def table(title, headers, rows, note='', widths=None):
    widths = widths or ['l'] * len(headers)
    out = [r'\par\medskip\noindent\begin{minipage}{\linewidth}\centering',
           r'\makeatletter\def\@captype{table}\makeatother', r'\caption{' + title + '}',
           r'\small\setlength{\tabcolsep}{4pt}\renewcommand{\arraystretch}{1.12}',
           r'\begin{tabular}{' + ''.join(widths) + '}', r'\toprule',
           ' & '.join(esc(h) for h in headers) + r' \\', r'\midrule']
    out += [' & '.join(esc(x) for x in row) + r' \\' for row in rows]
    out += [r'\bottomrule\end{tabular}']
    if note:
        out += [r'\par\vspace{4pt}\begin{minipage}{0.97\linewidth}\footnotesize ' + note + r'\end{minipage}']
    return '\n'.join(out + [r'\end{minipage}\par\medskip', ''])


def section(title):
    return '\n\\section{' + title + '}\n'


def figure(name, caption, height='.65'):
    return (r'\par\medskip\noindent\begin{minipage}{\linewidth}\centering' + '\n'
            + r'\makeatletter\def\@captype{figure}\makeatother' + '\n'
            + r'\includegraphics[width=0.98\linewidth,height=' + height + r'\textheight,keepaspectratio]{figures/' + name + '}'
            + '\n\\caption{' + caption + '}\n\\end{minipage}\\par\\medskip\n')


def preamble(member, title):
    return r'''\documentclass[UTF8,fontset=fandol,zihao=false,11pt,a4paper]{ctexart}
\usepackage[margin=24mm,headheight=16pt]{geometry}
\usepackage{amsmath,amssymb,booktabs,array,graphicx,xcolor,fancyhdr,hyperref}
\setmainfont{lmroman10-regular.otf}[BoldFont=lmroman10-bold.otf,ItalicFont=lmroman10-regular.otf,SlantedFont=lmroman10-regular.otf]
\setsansfont{lmroman10-regular.otf}[BoldFont=lmroman10-bold.otf]
\setCJKsansfont{FandolSong-Bold.otf}
\setmonofont{lmmono10-regular.otf}
\DeclareMathSizes{10.95}{10}{7}{7}
\DeclareMathSizes{10}{10}{7}{7}
\DeclareMathSizes{9}{9}{7}{7}
\DeclareMathSizes{8}{8}{7}{7}
\ctexset{section={format=\large\bfseries},subsection={format=\normalsize\bfseries},subsubsection={format=\normalsize\bfseries}}
\definecolor{ink}{HTML}{17324D}
\hypersetup{colorlinks=true,linkcolor=ink,urlcolor=ink,citecolor=ink,pdfauthor={Airbnb Host Comparison Study},pdftitle={''' + title + r'''}}
\pagestyle{fancy}\fancyhf{}
\fancyhead[L]{\small Airbnb 房东规模比较}
\fancyhead[R]{\small 成员 ''' + member + r''' · 初审稿}
\fancyfoot[C]{\small\thepage}
\renewcommand{\headrulewidth}{0.3pt}
\linespread{1.14}
\setlength{\parskip}{4pt}
\setlength{\emergencystretch}{2em}
\setcounter{tocdepth}{2}
\begin{document}
\hypersetup{pageanchor=false}
\begin{titlepage}
\color{ink}
\vspace*{18mm}
{\large 可复现观察性研究\par}
\vspace{13mm}
{\Huge\bfseries 成员 ''' + member + r''' 研究报告\par}
\vspace{9mm}
{\LARGE\bfseries ''' + title + r'''\par}
\vspace{10mm}
{\large 伦敦 · 悉尼 · 曼谷 · 东京\par}
\vspace{20mm}
\noindent\rule{\linewidth}{0.8pt}
\vspace{5mm}
\noindent 研究期：2026 年 9 月官方快照\par
\noindent 报告版本：2026 年 11 月 25 日，初步审阅版 v1.0\par
\noindent 样本：179,679 条房源；83,756 条主旅游样本\par
\noindent 来源：Inside Airbnb，CC BY 4.0\par
\vfill
{\normalsize 本报告采用共同的数据、模型和质量门槛，独立组织本方论证。所有价差、评分和文本结果均为观察性关联。数据不包含实际订单、营收或安全事故。\par}
\end{titlepage}
\pagenumbering{roman}
\hypersetup{pageanchor=true}
'''


REFERENCES = [
    ('ia', 'Inside Airbnb. Get the Data; Data Assumptions; Data Policies. 2026 年 9 月四城 listings / reviews，CC BY 4.0。', 'https://insideairbnb.com/get-the-data/'),
    ('assumptions', 'Inside Airbnb. Data Assumptions：位置模糊、评论选择性与不可售日解释。', 'https://insideairbnb.com/data-assumptions/'),
    ('londonpaper', 'Quattrone G. 等 (2016). Who Benefits from the Sharing Economy of Airbnb? 作者论文。', 'https://arxiv.org/abs/1602.02238'),
    ('sydneypaper', 'Thackway, Ng, Lee, Shi, Pettit (2022). Spatial Variability of the Airbnb Effect. ISPRS International Journal of Geo-Information, 11(1), 65.', 'https://doi.org/10.3390/ijgi11010065'),
    ('bangkokpaper', 'Khotcharee, Fukushima (2023). The Conversion Tendency of Rental Housing to Airbnb Properties in inner Bangkok. Urban and Regional Planning Review, 10, 243 起。', 'https://doi.org/10.14398/urpr.10.243'),
    ('tokyopaper', '馬場かおり、藤賀雅人 (2023). 东京各区民泊实施限制与区位倾向（题名中译）. 日本建築学会技術報告集, 29, 1537 起。', 'https://doi.org/10.3130/aijt.29.1537'),
    ('ovb', 'Cinelli C., Hazlett C. (2020). Making Sense of Sensitivity: Extending Omitted Variable Bias. Journal of the Royal Statistical Society, Series B. DOI: 10.1111/rssb.12348.', 'https://carloscinelli.com/files/Cinelli%20and%20Hazlett%20-%20Making%20Sense%20of%20Sensitivity.pdf'),
    ('overlap', 'Li F., Morgan K. L., Zaslavsky A. M. (2018). Balancing Covariates via Propensity Score Weighting. Journal of the American Statistical Association. DOI: 10.1080/01621459.2016.1260466.', 'https://www2.stat.duke.edu/~fl35/papers/psweight_final.pdf'),
    ('londonlaw', 'UK Parliament (2026-06-30). London short-term lets: written answer to question 11673. 90 晚规划豁免及条件。', 'https://questions-statements.parliament.uk/written-questions/detail/2026-06-22/11673/'),
    ('nsw', 'NSW Government (2024-02). Short-term Rental Accommodation Legislative Framework: FAQ, 第 3–4 页。', 'https://www.planning.nsw.gov.au/sites/default/files/2024-02/stra-legislative-framework-faq.pdf'),
    ('japanlaw', 'Japan Tourism Agency. Private Lodging Business Act：届出住宅路径、180 日上限与地方条例。', 'https://www.mlit.go.jp/kankocho/minpaku/overview/minpaku/law1_en.html'),
    ('shinjuku', '新宿区. 住宅宿泊事业与新宿区规则（页面题名中译）：住居专用地域和实施时段。', 'https://www.city.shinjuku.lg.jp/kenkou/eisei03_002086.html'),
    ('thailaw', 'Thailand Royal Gazette (2023-08-30). Ministerial Regulation No. 2, B.E. 2566, 第 1–2 页。小规模住宿例外的房数、人数及程序条件。', 'https://ratchakitcha.soc.go.th/documents/140A052N0000000001200.pdf'),
]


def bibliography():
    lines = [r'\clearpage\addcontentsline{toc}{section}{参考文献}', r'\begin{thebibliography}{99}\raggedright']
    for key, description, url in REFERENCES:
        lines.append(r'\bibitem{' + key + '}' + esc(description) + ' '
                     + r'\href{' + url.replace('%', r'\%') + r'}{原文链接}。')
    lines.append(r'\end{thebibliography}')
    return '\n'.join(lines)


def main():
    audit = json.loads((SUP / 'audit.json').read_text())
    assert audit['status'] == 'verified' and audit['structured_replay']['recomputed']
    for path in [SUP / 'audit.json', SUP / 'review_source_manifest.json',
                 BASE / 'run_manifest.json', SUP / 'regional_price.png', ROOT / 'config/analysis.yml']:
        INPUTS[str(path.relative_to(ROOT))] = file_sha256(path)
    coefficients = read(BASE / 'coefficients.csv')
    primary = coefficients.loc[coefficients.covariate_spec.eq('X') & coefficients.price_policy.eq('raw')
                               & coefficients.minimum_reviews.eq(0)]
    quality = read(ROOT / 'reports/shared/audit_summary.csv').set_index('city')
    sensitivity = read(ROOT / 'reports/rigorous_review/sensitivity.csv')
    boot = pd.concat([read(SUP / 'bootstrap' / c / 'bootstrap_summary.csv') for c in CITIES])
    region = read(SUP / 'structural/regional_models.csv')
    omitted = read(SUP / 'structural/omitted_confounder_grid.csv')
    topics = read(SUP / 'text/all_topic_differences.csv')
    available = read(SUP / 'availability/models.csv')
    ml = read(BASE / 'ml_metrics.csv')
    language = {c: read(SUP / 'text' / c / 'language_estimates.csv') for c in CITIES}
    for member in ['A', 'B']:
        dest = OUT / f'member_{member}'
        (dest / 'figures').mkdir(parents=True, exist_ok=True)
        title = '单房源经营者的价值与沟通优势：证据及边界' if member == 'A' else '规模化经营的预算优势与标准化服务假说检验'
        focus = ['review_scores_value', 'review_scores_communication'] if member == 'A' else [
            'review_scores_cleanliness', 'review_scores_checkin', 'review_scores_accuracy']
        doc = [preamble(member, title), r'\section*{摘要}\addcontentsline{toc}{section}{摘要}']
        if member == 'A':
            doc += [r'''本报告检验单房源经营者是否在旅客价值感和沟通体验上具有可观察优势。使用四城同口径整套短住主样本，按房东聚类推断，分别比较未调整、区位调整、物理属性调整和共同支持重叠总体。伦敦与悉尼的价值、沟通及总体公开评分方向稳定支持 S 组；重估倾向权重的房东簇 bootstrap 保留这些方向。价格论据则必须收窄：悉尼调整后的 P 组挂牌溢价在房源等权模型为正，但重叠 bootstrap 区间跨零，不能主张典型单房源经营者普遍更便宜。

东京和曼谷的调整挂牌折价构成对我方价格主张的直接反证。新跨城文本中，个性化沟通和正面价值提及没有一致组间差异，故不能从评分进一步推断“人情味”机制。四城地域案例及当地制度说明，规模、区位和产品构成需要共同分析。本文可以支持的结论是：在伦敦和悉尼的可观察市场内，S 房源值得作为公开评分较高的比较对象；这一结论不等于规模造成服务改善，也不等于存在普遍价格优势。''']
        else:
            doc += [r'''本报告检验多房源经营者的标准化服务与预算效率主张。使用与成员 A 完全相同的四城主样本、控制变量与质量门槛。现有清洁、入住和描述准确度评分没有支持 P 组普遍优于 S 组；伦敦与悉尼方向相反，公开低分概率也不支持“规模化更可靠”的普遍说法。上述反证属于本报告的核心结果。

我方较有支撑的论点是有地域条件的预算优势：东京 P 组挂牌折价在主回归、主要片区、开放程度敏感性和重估权重 bootstrap 中保留。曼谷全市也出现折价，但片区结果和重叠 bootstrap 的稳定性不足，必须降低证据等级。服务机制、实际运营效率和风险事件均未直接观测，因此低价不能自动归因为规模经济。报告将我方最终立场限定为：部分亚洲市场存在规模化房源的预算选择价值；其服务品质必须结合具体房源独立审查。''']
        doc += [r'''\par\noindent\textbf{关键词：}Airbnb；房东经营规模；公开评分；共同支持；房东聚类；地域异质性。
\par\noindent\textbf{审阅口径：}全文差异均为 P 减 S。价格单位为城内百分比；评分为 1--5 分上的分差；低分与文本为百分点。正负方向本身不等于显著或因果效果。
\clearpage\begingroup\small\linespread{1.0}\selectfont\setlength{\parskip}{0pt}\tableofcontents\endgroup\clearpage\pagenumbering{arabic}
''']
        doc += [section('研究问题、竞争主张与估计对象'), r'''
本研究讨论旅客在同一城市内选择房源时，平台观察到的经营规模是否提供有用的价格与公开体验信息。竞争主张分别为：小规模经营可能带来沟通和价值感优势；规模化经营可能带来流程一致性、价格效率和服务稳定性。两者都需接受相同结果和反证检验，不能通过更换城市、阈值或分母使某一方获胜。

经营规模采用 \texttt{calculated\_host\_listings\_count}：S=1，M=2--4，P$\geq$5，未知值保持未知。它是同一市场中平台可见组合规模的代理变量，不代表公司身份、法律产权或实际管理团队。M 单列进入主回归；P 的结论不能借用 M 的有利结果。

主样本要求 \texttt{room\_type = Entire home/apt}，且有效整数最短住宿为 1--3 晚。该条件只表示基础规则与三晚需求兼容，没有检验具体日期是否连住三晚可订。结果适用范围为相应结局可观察、控制变量可用且满足模型支持门槛的房源。每个结局的样本不同，本文逐表报告房源数 $N$ 和房东簇数 $H$。

X 模型描述物理和区位控制后的条件关联；O 模型面向重叠权重强调的可比总体。二者并非同一个估计目标。房东等权、评论数量限制、开放程度限制等敏感性分析也会改变总体，不能当作同一参数的重复测量。价格只按城市本币建模，绝不混合 GBP、AUD、THB、JPY 原始数值。''']
        doc += [section('数据获取、清理与质量审计'), r'''
原始来源为 Inside Airbnb 官方详细房源与评论文件\cite{ia,assumptions}。四城采用各自 2026 年 9 月快照，明确日期差，不把四城当作严格同一天的市场实验。已缓存文件复用，不覆盖 raw；通过 gzip/CSV 验证后记录 URL、字节、行数和 SHA256。原始评论、身份映射及私有样本键不纳入公开报告。

房源以城市、快照日期、房源 ID 为唯一键。评论是多对一关系，先清理和聚合到房源再连接，并检查连接前后行数及一对一契约。价格和评分缺失不填零。主样本、结局可观察、有效控制和共同支持的筛选分别记录，不将缺价房源暗中归为低价。''']
        rows = []
        for city in CITIES:
            q = quality.loc[city]
            rows.append([CN[city], str(q.snapshot_date)[5:], q.currency, f'{q.listings_source_rows:,}',
                         f'{q.listings_main_total:,}', f'{q.listings_main_S:,}', f'{q.listings_main_M:,}', f'{q.listings_main_P:,}'])
        doc += [table('数据快照与主样本流', ['城市', '快照', '货币', '原始房源', '主样本', 'S', 'M', 'P'], rows,
                      '快照年份均为 2026；总房源 179,679，主样本 83,756。来源：Inside Airbnb。')]
        rows = []
        for city in CITIES:
            q = quality.loc[city]
            def cover(field, arm, row=q):
                return f'{100*row[f"listings_{field}_valid_main_{arm}"]/row[f"listings_main_{arm}"]:.1f}'
            rows.append([CN[city], cover('price', 'S')+' / '+cover('price', 'P'),
                         cover('rating', 'S')+' / '+cover('rating', 'P'), f'{int(q.reviews_source_rows):,}',
                         f'{int(q.reviews_quarantined_duplicate_rows):,}', f'{int(q.reviews_future_reviews):,}'])
        doc += [table('分组结局覆盖与评论排除', ['城市', '有价 S/P (%)', '有总评 S/P (%)', '源评论', 'ID冲突隔离', '快照后排除'], rows),
                r'''伦敦的有价覆盖尤其不对称，因此有价房源价差不能代表全部房源。评分同样只来自公开反馈，不能推断未入住者或未评论者的体验。四城共 5,551,842 条原始评论，这不是最终可分析评论数。

\textbf{东京评论存在严重来源限制。}698,392 行、约 41.64\% 的源评论因 ID 冲突隔离；156,809 个重复 ID 都跨房源且载荷不同。伦敦与悉尼对应冲突 ID 为 4,249 和 27，曼谷未发现。它们不是可以任意保留第一行的完全重复。成因未确定，本文不擅自修补标识，也不把问题归因于平台行为。东京文本只代表隔离后保留的语料；人工标注亦不能恢复这种来源选择造成的代表性损失。房源文件的挂牌价和累计评分不是从这些评论行重新计算而来。
''']
        doc += [section('模型设计与推断纪律'), r'''
\subsection{回归与可比较总体}
对城内房源 $i$ 的连续结局，依次估计 U（未调整）、L（区位与粗产品类型）和 X（再加入容量、卧室、床、卫浴及可用设施）：
\begin{equation}
y_i=\alpha+\beta_M 1(M_i)+\beta_P 1(P_i)+X_i'\gamma+\varepsilon_i.
\end{equation}
价格令 $y_i=\log(p_i)$，展示 $100[\exp(\beta_P)-1]$；评分保留分值。标准误按城内房东聚类，置信区间使用房东簇数对应的自由度。不同房源由同一房东经营时，不将其视为独立经营者。

响应率、超级房东与同期评论可能是结果、选择指标或中介，不能自动加入基线控制。低总体评分定义为严格低于 4.5、4.7 或 4.8，采用 GLM 的标准化概率差；诊断失败时允许已声明的聚类线性概率模型回退。低分是房源公开评价事件，绝不是事故率、取消率或投诉工单率。

\subsection{重叠权重、门槛与不确定性}
S/P 比较估计倾向概率 $e(X)$，P 使用 $1-e(X)$、S 使用 $e(X)$ 的重叠权重\cite{overlap}；先按预定产品/区位层限制，再处理共同支持。有效样本量定义为 $(\sum w)^2/\sum w^2$。每组至少 100 套房源、30 个房东，目标 ESS 至少 80，最大绝对 SMD 不超过 0.10。惩罚逻辑回归和支持截取不保证自动精确平衡，门槛必须实测。

每城 499 次按 S/P 分层有放回重抽完整房东簇，重新拟合倾向、支持和权重；重复房东副本单独编号。原点门槛失败或成功重复不足 90\%，拒绝发布区间。通过者使用探索性百分位 95\% 区间；非光滑支持边界与 499 次的尾部模拟误差仍限制覆盖率。失败重复全部保留。

\subsection{多重检验与敏感性}
主结果每城预设的价值、沟通、清洁、入住和准确度五项评分统一 BH；总体评分单列。扩展中地域 84 个槽位、文本 104 个槽位、开放程度 56 个槽位分别组成探索性 BH 检验族，失败槽位以 $p=1$ 保留。每族校正不等于控制整个研究全部问题的错误率。未经校正的区间不可直接冒称校正后显著。

其他检验包括价格截尾/缩尾、分位数、至少 5/10 条评论、房东等权、剔除头部 P 房东及共同可观察结果样本。遗漏混杂按偏 $R^2$ 计算消除当前 X 点估计所需强度\cite{ovb}。这些检验衡量脆弱性，不消除未观察装修、微区位和住客选择带来的混杂。
''']
        doc += [section('主结果：价格与本方核心结局')]
        price = primary.loc[primary.experiment_id.eq('E3')]
        rows = []
        for city in CITIES:
            x = price.loc[price.city.eq(city)].iloc[0]
            u = coefficients.loc[coefficients.city.eq(city) & coefficients.experiment_id.eq('E3') & coefficients.covariate_spec.eq('U') & coefficients.price_policy.eq('raw') & coefficients.minimum_reviews.eq(0)].iloc[0]
            rows.append([CN[city], number(u.display_coef_P, 2, True), effect(x, 2), f'{x.N_listings:,}', f'{x.N_hosts:,}'])
        doc += [table('挂牌价：未调整与 X 调整关联', ['城市', 'U (%)', 'X (%) [95% CI]', 'N', 'H'], rows,
                      'P 减 S；价格为本币挂牌字段的城内相对差异，非实付金额。所有区间按房东聚类。')]
        if member == 'A':
            doc += [r'''伦敦原始 P 溢价在区位和物理控制后接近零，说明产品构成对粗比较很重要。悉尼 X 中 P 更贵，但该结论不能替代重叠或房东等权结果。东京和曼谷的折价是我方必须承认的反例；不能因为本方讨论“性价比”就删去这些市场。

价值评分本身混合住客对价格与住宿的主观判断，不是每单位货币的客观福利。沟通评分同样是房源累计公开反馈，不直接度量每次消息的响应时间。两项结局应独立报告，不能把评分差自动解释成个性化照顾机制。''']
        else:
            doc += [r'''东京和曼谷的条件挂牌折价为我方提供了预算论据，但其含义仅是相近可观察房源条件下的相对标价。未观察服务组合、装修、许可路径和微区位都可能参与解释，不能将折价直接命名为规模经济。悉尼溢价和伦敦近零差异限制了跨市场推广。

标准化服务假说的直接可观察检验是清洁、入住和描述准确度。四城这些评分没有支持 P 普遍占优。尤其伦敦和悉尼，三项方向均不利于 P。承认这一反证后，我方仍可讨论预算与具体产品的适配性，但不能继续主张规模化普遍更可靠。''']
        rows = []
        for city in CITIES:
            for outcome in focus + ['review_scores_rating']:
                r = primary.loc[primary.city.eq(city) & primary.outcome.eq(outcome) & primary.experiment_id.eq('E4')].iloc[0]
                rows.append([CN[city], LABEL[outcome], effect(r), qvalue(r.fdr_q_value), f'{r.N_listings:,}', f'{r.N_hosts:,}'])
        doc += [table('本方核心评分与总体评分：X 模型', ['城市', '结局', 'P−S [95% CI]', '核心q', 'N', 'H'], rows,
                      '评分单位为分。核心 q 属每城五项评分族；总体评分的 q 留空表示未进入该族，并非检验失败。')]
        if member == 'B':
            rows = []
            for city in CITIES:
                for r in primary.loc[primary.city.eq(city) & primary.experiment_id.eq('E5')].sort_values('low_score_threshold').itertuples():
                    rows.append([CN[city], number(r.low_score_threshold, 1), effect(r, 2), f'{r.N_listings:,}', f'{r.N_hosts:,}'])
            doc += [r'\subsection{公开低分的检验}', table('总体评分严格低于阈值的概率差', ['城市', '阈值', 'P−S (百分点) [95% CI]', 'N', 'H'], rows,
                       '三个阈值全部报告。各行具体 GLM / 线性概率回退见完整系数表；这些区间是名义区间。'),
                    r'''伦敦和悉尼的公开低分概率差在三个阈值下方向一致；曼谷在较高阈值下也不利于 P。东京低分差较小且对阈值敏感。评分被选择性观察，因此这些差异不代表随机抽取旅客的负面事件概率，更不能推断实际安全风险。''']
        # Two scientific vector figures, generated from the same rows printed above.
        fig, axes = plt.subplots(1, len(focus), figsize=(9, 4), squeeze=False)
        for ax, outcome in zip(axes[0], focus, strict=True):
            data = primary.loc[primary.experiment_id.eq('E4') & primary.outcome.eq(outcome)].set_index('city').loc[CITIES]
            ax.errorbar(data.display_coef_P, range(4), xerr=[data.display_coef_P-data.display_ci_low, data.display_ci_high-data.display_coef_P], fmt='o', color='#1b596d', capsize=3)
            ax.set_yticks(range(4), [f'{c.title()}\nN={int(data.loc[c,"N_listings"]):,}, H={int(data.loc[c,"N_hosts"]):,}' for c in CITIES], fontsize=7)
            ax.invert_yaxis()
            ax.axvline(0, color='grey', lw=.7)
            ax.set_title(outcome.replace('review_scores_', '').title(), fontsize=10)
            ax.set_xlabel('P - S score points', fontsize=8)
        fig.suptitle('X-adjusted associations | nominal host-cluster 95% CI', fontsize=11)
        fig.tight_layout()
        fig.savefig(dest / 'figures/core_scores.pdf', metadata={'CreationDate': None})
        plt.close(fig)
        shutil.copyfile(SUP / 'regional_price.png', dest / 'figures/regional_price.png')
        doc += [figure('core_scores.pdf', '本方核心评分的方向与名义区间。四城 2026 年 9 月快照；S=1、M=2--4、P 至少 5；整套、最短 1--3 晚。来源：Inside Airbnb，按已执行 X 模型绘制。', '.4')]
        doc += [section('稳健性、失败估计与遗漏混杂'), r'''
\subsection{重新估计权重的房东簇 bootstrap}
下表与 X 对应不同总体。原点样本量只描述原始 O 样本；每次 bootstrap 的样本量和门槛会变化。成功次数不足时，不展示由少数成功重复拼出的“稳定区间”。本轮 28 项原点结果中 20 项可发布探索区间，8 项被拒绝。''']
        rows = []
        for city in CITIES:
            for outcome in ['price_local', *focus, 'review_scores_rating']:
                r = boot.loc[boot.city.eq(city) & boot.outcome.eq(outcome)].iloc[0]
                bounds = '['+number(r.display_ci_low, 3, True)+', '+number(r.display_ci_high, 3, True)+']' if r.interval_status == 'exploratory' else '拒绝发布'
                rows.append([CN[city], LABEL[outcome], number(r.display_coef, 3, True), bounds,
                             f'{r.draws_success}/499', f'{int(r.N):,}', f'{int(r.N_hosts):,}'])
        doc += [table('重叠总体：点估计与重估权重区间', ['城市', '结局', '原点差', '95%区间', '成功', 'N', 'H'], rows,
                      '价格为百分比，评分为分值。“—”是原点门槛失败。全部区间为探索性。')]
        doc += [r'''伦敦价格 0/499 次通过，不能解释为价差为零；其六项评分全部通过 499 次。曼谷价格仅 240/499 次通过，评分原点亦失败，故主回归折价不能自称得到稳定匹配确认。悉尼价格区间跨零，评分方向较稳定。东京价格折价保留，而小幅评分差不能扩写为明显体验差异。

\subsection{改变分母和权重}
房东等权让每个房东在结果样本中的总权重相同，回答“典型被观察房东”问题；原模型回答“典型被观察房源”问题。剔除头部 P 房东用于检查少数大组合的影响；共同结果样本检查各结局可观察性是否改变结论。下表不把估计对象变化伪装成主结果的完全替代。''']
        rows = []
        for city in CITIES:
            for variant, vname in [('equal_host', '房东等权'), ('drop_top_1pct_P_hosts', '去头部1%'), ('joint_observed', '共同观察')]:
                r = sensitivity.loc[sensitivity.city.eq(city) & sensitivity.outcome.eq('price_local') & sensitivity.variant.eq(variant)].iloc[0]
                rows.append([CN[city], vname, effect(r, 2), f'{r.N_listings:,}', f'{r.N_hosts:,}'])
        doc += [table('价格：样本和权重敏感性', ['城市', '变体', 'P−S (%) [95% CI]', 'N', 'H'], rows)]
        rows = []
        for city in CITIES:
            x = omitted.loc[omitted.city.eq(city)].drop_duplicates('outcome').set_index('outcome')
            rows.append([CN[city], *[f'{100*x.loc[o,"equal_strength_r2_to_zero"]:.2f}' for o in ['price_local', *focus, 'review_scores_rating']]])
        doc += [r'\subsection{未观察混杂敏感性}', r'''
令遗漏变量与规模的偏解释度为 $r_D$，与结果的偏解释度为 $r_Y$。残差范数给出的偏差幅度为
\begin{equation}
B=\sqrt{\frac{r_Yr_D}{1-r_D}}\sqrt{\frac{SSE_Y}{SSE_D}}.
\end{equation}
令 $r_D=r_Y$，求能将当前 X 点估计推至零的等强度阈值。它不是显著性阈值，不使用独立同分布标准误代替房东聚类推断。未知装修、区位和住客构成实际达到多大强度，尚未识别。''',
                table('点估计归零所需的等强度偏解释度', ['城市', '价格', *[LABEL[x] for x in focus], '总体'], rows, '数字为偏 $R^2$ 的百分数。小阈值意味着点估计容易被遗漏关联改变；不是因果识别证明。')]
        rows = []
        for city in CITIES:
            for r in available.loc[available.city.eq(city) & available.outcome.eq('price_local')].itertuples():
                rows.append([CN[city], int(r.minimum_availability_days), effect(r, 2), f'{r.N_listings:,}', f'{r.N_hosts:,}'])
        doc += [r'\subsection{开放程度与时间验证}', table('至少 1/90 日开放房源的 X 价格关联', ['城市', '至少开放日', 'P−S (%) [95% CI]', 'N', 'H'], rows),
                r'''开放程度使用现有 \texttt{availability\_365} 的有效 0--365 整数值。四城主样本中该字段未发现缺失或非法值，但筛选会改变目标总体，并可能受经营策略和需求影响。因此它是选择敏感性，不是自动更无偏的控制。开放日数不能推算实际入住，更不证明连续三晚可订。尚无晚于本轮快照的已核验官方标签，真正未来预测未完成。''']
        doc += [section('文本处理、语言选择与测量边界'), r'''
四城均按 S/P 分层随机抽取最多各 600 套有近 365 日有效评论的主样本房源，再每套最多抽 20 条清理后评论。固定随机种子，评论顺序用保留的私有 HMAC 键确定。语言识别采用固定种子的 langdetect；只对英文运行冻结的 13 类否定感知规则，不在新城市结果上重新调参。

实际抽取 4,800 套房源、52,245 条评论，其中识别为英文 37,287 条。语言比例按房源和评论两阶段入样概率加权，是清理后目标评论总体的估计；不是全市普查，也没有提供完整的设计型语言比例区间。主题先在房源内聚合，再控制物理、区位、文本长度及评论距快照时间，按房东聚类。至少 1/5 条样本英文评论的两种分母情景全部保留。''']
        rows = []
        for city in CITIES:
            for arm in ['S', 'P']:
                f = language[city].loc[language[city].host_scale.eq(arm)]
                rows.append([CN[city], arm, 600, int(f.sampled_reviews.sum()), f'{100*f.loc[f.language.eq("en"),"estimated_share"].sum():.2f}'])
        doc += [table('两阶段文本样本与加权英文覆盖', ['城市', '组别', '房源', '抽样评论', '英文比例估计 (%)'], rows)]
        selected_topics = ['personal_communication', 'positive_value'] if member == 'A' else ['noise', 'maintenance_issue']
        tnames = dict(personal_communication='个性化沟通', positive_value='正面价值', noise='噪音提及', maintenance_issue='维修问题')
        rows = []
        for city in CITIES:
            for topic in selected_topics:
                r = topics.loc[topics.city.eq(city) & topics.outcome.eq(topic) & topics.minimum_sampled_english.eq(1)].iloc[0]
                rows.append([CN[city], tnames[topic], effect(r, 2), qvalue(r.exploratory_q), int(r.N_listings), int(r.N_hosts)])
        doc += [table('冻结规则的探索性主题差异', ['城市', '主题', 'P−S (百分点) [95% CI]', 'q', 'N', 'H'], rows,
                      '至少 1 条样本英文评论。q 来自四城、13 主题、两分母的完整 104 槽位族；全部失败记录保留。')]
        if member == 'A':
            doc += [r'''个性化沟通和正面价值均没有跨城一致的差异。评分支持不等于文本机制支持，故我方不能用“单房源必然更有人情味”代替测量结果。未观察到提及差异也不证明两个群体体验完全等价：规则可能漏检，评论有选择性，统计区间只覆盖部分不确定性。''']
        else:
            doc += [r'''新增样本中，悉尼维修问题提及较高，属于对 P 不利的探索线索；其余所列主题不能提供统一跨城结论。无提及并非无故障，规则阳性也不等于事件已被客观确认。尤其清洁与入住主题在原验证中未达到门槛，不能用于补出标准化服务优势。''']
        doc += [r'''
原悉尼参照由 AI 辅助盲标产生，350 条开发/参照项中的 118 条留出样本被后续研发复用；它不是全新的独立人类金标。新一轮准备 765 条双人盲标项，每城每房东最多一条，排除旧标注的 261 个房东，按 S/P 与英文/非英文分层。两份标签目前为空，没有把材料准备冒充人类实验完成。

跨城规则的分类误差、语言误差、两阶段抽样变异与东京冲突隔离选择尚未完整进入回归区间。新增主题一律保持探索级别，不因名义显著或 BH 通过而自动升级为已验证的服务指标。''']
        doc += [section('四城地域案例与当地文献'), r'''
地域案例按各城主样本量最大的三个片区选择，而不是按显著性选择。片区内重复七个 X 结果，全部 84 个槽位一起探索性 BH。地理名称来自提供者清洗字段，尚未逐项匹配现行行政或土地用途边界。以下为统计区域案例，没有编造经营者访谈或评论引语。

文献是问题导向的定向检索，不是系统综述。优先核对出版社、作者仓储与政府原文，明确研究年代和因变量。历史住房销售价格研究不能直接充当本轮夜间标价效应；法规仅提出选择机制，未通过许可证、执法或土地用途数据识别政策影响。
''']
        cases = {
            'london': r'''伦敦三个主要片区的价差区间跨零，总体评分方向支持 S。Quattrone 等将房源与人口普查及酒店分布联系，说明供给与社会经济区位结构需共同考察\cite{londonpaper}；其历史分布不能替代 2026 年结果。2026 年 6 月英国议会答复指出，符合 council-tax 等条件的住宅可获得每年最多 90 晚的规划豁免，超过需规划许可\cite{londonlaw}。本研究没有实际出租日数和许可匹配，不能据规模或可售日数判定违法。''',
            'sydney': r'''悉尼的 Sydney 与 Waverley 评分方向支持 S；Waverley 的正挂牌价差在名义区间上排除零，但全地域族校正后未达 0.05。Pittwater 因 P 房东不足拒绝推断。Thackway 等研究显示 Airbnb 与悉尼住房市场关系存在空间异质性，但其因变量为住宅销售价格\cite{sydneypaper}，不能移作夜间标价机制。NSW 框架区分房东同住与非同住，Greater Sydney 非同住通常受 180 日上限，连续至少 21 日预订另有计日规则\cite{nsw}。平台整套标签不是法律分类，Pittwater 数据名称也需与现行地域对应；Byron 的规则不能直接套用。''',
            'bangkok': r'''全市挂牌折价在 Vadhana 和 Khlong Toei 的单独比较中区间跨零；Huai Khwang 因支持门槛失败，不能以全市平均关系描述每个旅游片区。Khotcharee 与 Fukushima 研究内城出租住房转为 Airbnb 的机制，区分公寓与共管公寓，并发现轨交邻近不构成统一解释\cite{bangkokpaper}。泰国 2023 年皇家公报的小规模住宿例外涉及最多 8 房、30 人以及检查和受理程序\cite{thailaw}；这里的住宿场所单位与账号 P 至少 5 套不相同。许可信息缺失，本文不以“不合法”解释低价。''',
            'tokyo': r'''东京新宿、墨田和台东的挂牌折价在探索性地域校正后保留，而总体评分方向不完全一致：新宿点估计为正且区间跨零。馬場与藤賀讨论各区民泊实施限制及土地利用差异\cite{tokyopaper}，支持逐区检查。国家住宅宿泊事業届出路径有每年 180 日上限\cite{japanlaw}，但不能施加给所有旅馆业许可住宿；新宿住居专用地域还限制星期一中午至星期五中午的实施\cite{shinjuku}。本研究没有逐套用途与许可匹配，不能据此声称规则造成折价。''',
        }
        for city in CITIES:
            doc += [r'\subsection{' + CN[city] + '}']
            rows = []
            for r in region.loc[region.city.eq(city) & region.outcome.isin(['price_local', 'review_scores_rating'])].itertuples():
                # Keep labels compact enough for readable tables without scaling fonts.
                place = r.neighbourhood.replace('Kensington and Chelsea', 'Kensington/Chelsea')
                rows.append([place, LABEL[r.outcome], effect(r, 3), qvalue(r.exploratory_q), int(r.N_listings), int(r.N_hosts)])
            doc += [table(CN[city]+'主要片区的价格与总体评分', ['片区', '结局', 'P−S [95% CI]', 'q', 'N', 'H'], rows,
                          r'价格为百分比，评分为分值；区间名义 95\%，q 对完整 84 槽位族校正。',
                          ['p{34mm}', 'l', 'l', 'r', 'r', 'r']), cases[city]]
        doc += [figure('regional_price.png', '各城样本量前三片区的挂牌价关系。图中红字为门槛失败；未把失败绘成零。快照、样本、N/H 与来源标注见图。', '.76')]
        doc += [section('预测模型与旅客偏好情景'), r'''
预测任务检验规模字段是否提供额外信息，不识别规模的因果作用。M0 使用物理和区位变量，M1 加入规模组，M2 加入同期流程/表现字段。每个结局保持相同五折 GroupKFold，按房东划分，预处理仅在训练折拟合。线性 Ridge 与直方图梯度提升分别评估。M2 含可能的结果或中介，只能作同期描述性预测；本次主流水线没有将新增文本作为已验证未来特征。
''']
        rows = []
        for r in ml.loc[ml.evaluation.eq('GroupKFold out-of-fold')].itertuples():
            rows.append([LABEL[r.outcome], 'Ridge' if r.model == 'Ridge' else '梯度提升', r.spec,
                         number(r.RMSE, 4), number(r.MAE, 4), number(r.RMSE_diff_vs_M0, 4, True)])
        doc += [table('同快照房东分组验证的预测性能', ['结局', '模型', '规格', 'RMSE', 'MAE', '相对M0的RMSE差'], rows,
                      '总体评分 N=70,916、H=33,389；价值评分 N=70,894、H=33,373。越小越好。各行是跨城组合预测，不混合不同币种价格。'),
                r'''规模字段带来的误差改善有限，说明其提供部分信息但不能代替具体房屋特征。M2 改善较大也不能证明未来预测能力：同期公开表现可能已经编码了结局信息。另有城市留出迁移结果，跨城差异不等于时间外验证。''']
        rows = []
        for city in CITIES:
            choice = read(BASE / city / 'choice_scenarios.csv')
            for scenario, label in [('budget', '预算'), ('cleanliness', '清洁'), ('communication', '沟通'), ('equal', '等权')]:
                t = choice.loc[choice.scenario.eq(scenario)]
                if t.empty:
                    continue
                denom = t.N_strata.iloc[0]
                s = t.loc[t.group.eq('S'), 'winner_share_sum'].sum()
                p = t.loc[t.group.eq('P'), 'winner_share_sum'].sum()
                rows.append([CN[city], label, int(denom), f'{100*s/denom:.1f}', f'{100*p/denom:.1f}'])
        doc += [table('声明偏好下的局部选择情景', ['城市', '偏好', '可比层数', 'S胜出份额 (%)', 'P胜出份额 (%)'], rows,
                      '目标维度权重 0.6，另两维各 0.2；等权时各为三分之一。并列按份额分配。只在有价且评分齐全的可比层内计算，非真实订房概率。'),
                r'''选择情景使用挂牌价、清洁与沟通，在局部可比层内做标准化和 Pareto 分析。分层、评分缺失与权重都影响结果；没有真实住客选择或成交数据，故不能把“胜出份额”解释成推荐成功率、市场份额或福利。它只展示相同数据在不同声明偏好下的权衡。''']
        doc += [section('本方论证、反驳与结论')]
        if member == 'A':
            doc += [r'''\subsection{我方可以成立的主张}
第一，伦敦与悉尼的价值、沟通和总体公开评分关系方向稳定；物理/区位调整、不同样本口径和重估权重后仍有支持。它为重视公开评分的旅客提供把 S 房源纳入对照的依据。第二，伦敦原始规模溢价在调整后大幅收窄，说明简单用经营规模推断价格或产品品质是不充分的。第三，部分片区评分方向与全市一致，但不必然延伸到所有片区。

\subsection{我方必须承认的反证}
东京和曼谷的挂牌折价支持对方的预算论据。悉尼价格对权重和可比总体敏感，不能将房源等权 X 的溢价概括为所有 S 房东更便宜。个性化沟通文本没有一致差异，故“人情味导致更高评分”的机制仍未验证。公开评分优势也可能受到住客选择、期望和未观察质量影响。

\subsection{对规模化标准化观点的回应}
标准化是经营方式假说，不能由房源数直接定义为已实现的服务质量。本研究清洁、入住与准确度没有支持 P 普遍占优；这使对方必须缩小其主张。与此同时，我方不能把对方的标准化主张失败，逻辑跳跃为“规模化必然更差、更危险”。未观察的真实事件不应出现在结论中。

\subsection{最终立场}
我方立场是有市场边界的公开体验比较：伦敦与悉尼的 S 房源在评分维度具有较稳固的观察性优势，可作为具体房源筛选的起点。旅行决策仍应同时核对片区、房屋配置、公开评价与标价。研究没有证明规模本身造成体验差异，也不支持全球统一的最优房东类型。''']
        else:
            doc += [r'''\subsection{我方可以成立的主张}
东京 P 房源的挂牌折价在 X、主要片区、开放程度限制和重估权重 bootstrap 中保留，形成较有支撑的预算选择论据。它说明单房源模式并不天然等于低价，也说明城市与产品选择是比较的核心。曼谷全市折价可作为补充观察，但不能获得与东京相同的稳健性评级。

\subsection{我方必须修正的原假说}
清洁、入住、准确度评分和公开低分概率没有支持 P 普遍更可靠；伦敦与悉尼多项结果支持相反方向。故我方放弃“规模化必然更标准、更优质”的强命题，保留有地域条件的预算优势命题。账号房源数不是流程执行质量的直接测量，低价也没有证明成本效率机制。

\subsection{对单房源优势观点的回应}
对方在伦敦和悉尼的公开评分论据应被承认，但不能推广为全球更高性价比，也不能把评分直接解释成个性化机制。亚洲挂牌折价、悉尼权重敏感性和文本空结果说明，价格、评分与评论主题是不同证据。我的反驳依赖这些具体边界，而不否认已经存在的评分差异。

\subsection{最终立场}
我方立场是：某些市场、尤其东京主要片区中，规模化房源具有可观察预算价值；服务表现需要逐项核查具体房源。对于曼谷，要同时披露全市折价与共同支持不稳定。本文不能就真实事故、取消、交易效率和合法性作比较，也不能据此宣布规模经营具有普遍因果优势。''']
        doc += [section('局限、证据等级与下一步'), r'''
\textbf{识别限制。}四城单期横截面是非实验设计。控制、匹配、bootstrap 与敏感性不会自动解决未知混杂；不存在已验证的工具变量、政策外生变动或时间面板识别。

\textbf{测量与选择。}挂牌价非成交价、评分为累计公开反馈；不同组缺价和缺评分可能非随机。快照时间有差异，地理坐标被模糊。东京冲突评论隔离尤其限制文本代表性。房东规模代理不等于公司或产权。

\textbf{文本验证。}765 条新盲标尚未由真实编码者完成；AI 参照与复用留出集不提供独立金标保证。语言选择、分类误差及两阶段抽样误差没有完全传入回归不确定性。所有新主题仅为探索。

\textbf{推断与多重性。}质量门槛失败意味着不能发布对应推断，非零效应的反面并不是零效应。多个探索族分别 BH 不提供全研究统一错误率保证。统计差异还需结合实际量级判断，微小评分差不能自动等于旅客可感知改善。

\textbf{外部资料。}后续官方快照、独立人工标签、交易/取消/投诉工单、逐套许可证与土地用途都尚缺。下一步可在真实标签固定后评估各城、组别和语言的分类表现；获得新快照后才开展时间外验证。政策文献只能形成待检验机制，不以文化标签或个案代替证据。''']
        doc += [bibliography(), r'\clearpage\appendix\begingroup\small\linespread{1.05}\selectfont\setlength{\parskip}{2pt}',
                section('复现与审阅附录'), r'\subsection{执行范围与验收}']
        doc += [r'主流水线运行标识：\texttt{' + RUN + r'}。149 个公共/私有产物在独立 scratch 重算中逐字节一致；528 个模型槽位中 465 成功、63 失败。独立发布审计检查 56 个模型样本、141,810 条预测成员关系、156 个预测指标、40 个既有报告估计与 8 个独立 OLS 重建。',
                r'''补充实验保存 13,972 条 bootstrap 尝试记录、448 行遗漏混杂网格、84 个地域槽位、104 个文本槽位和 56 个开放程度槽位。地域 64 成功/20 失败，文本 90 成功/14 失败，开放程度 56 成功。遗漏混杂与地域三个 CSV 也由最终代码逐字节复算；bootstrap 和跨城文本未全量第二次重跑，另有产物与数值审计。

最终研究代码测试 43 项通过。本文只重新组织已经执行的结果，不调整模型定义、不重抓数据、不产生新显著性。表格由 CSV 程序生成；图形使用相同系数及区间。PDF 是本次初审版排版，不改变统计证据等级。
\subsection{来源哈希与文件定位}
下列 SHA256 精确对应原始压缩文件。原始数据保持本地不可变且不随报告包分发。''']
        sources = json.loads((SUP / 'review_source_manifest.json').read_text())
        manifest = json.loads((BASE / 'run_manifest.json').read_text())
        for city in CITIES:
            listing_sha = manifest['sources'][city]['listings']['sha256']
            doc += [r'\noindent\textbf{' + CN[city] + r'} listings：\par{\scriptsize\ttfamily ' + listing_sha[:32] + r'\allowbreak ' + listing_sha[32:] + r'}\par',
                    r'\noindent reviews：\par{\scriptsize\ttfamily ' + sources[city]['sha256'][:32] + r'\allowbreak ' + sources[city]['sha256'][32:] + r'}\par']
        doc += [r'''
\subsection{可复核附件与阅读顺序}
项目根目录内，主系数为 \path{reports/runs/} 下对应运行目录的 \path{coefficients.csv}，包括每行的样本、房东数、样本哈希、模型类型和失败原因。补充表位于 \path{reports/supplement/} 的 \path{bootstrap/}、\path{structural/}、\path{text/} 和 \path{availability/}。\path{audit.json} 与 \path{replay.json} 保存验证状态。

数据登记见 \path{docs/source_register.md}；详细执行、故障及外部条件见 \texttt{docs/}补充实验执行记录\texttt{.md}；当地文献核对范围见 \texttt{docs/}地域文献检索记录\texttt{.md}；人工交接见 \texttt{docs/}独立人工验证交接\texttt{.md}。报告包内的清单记录生成脚本与输入表哈希。

建议初审依次核对：本方主张是否超过可观察指标；X 与 O 是否被正确区分；失败、空结果和地域反证是否充分呈现；未完成人工和时间外验证是否明确；政策背景是否被误写为因果机制。对某一表格的修改应回到源 CSV 和方法定义，不能仅修改展示数字。
\endgroup
\end{document}
''']
        path = dest / f'report_{member}.tex'
        path.write_text('\n\n'.join(doc), encoding='utf-8')
        print(path)
    manifest = dict(run_id=RUN, script_sha256=file_sha256(Path(__file__)), inputs=INPUTS,
                    sources='Inside Airbnb official local snapshots; no raw data republished',
                    outputs={str(p.relative_to(ROOT)): file_sha256(p) for p in OUT.glob('member_*/*') if p.suffix == '.tex'})
    (OUT / 'source_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')


if __name__ == '__main__':
    main()
