from pathlib import Path
from datetime import date
import math
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(r"D:\Projects\大创")
WORK = ROOT / ".report_work"
WORK.mkdir(exist_ok=True)
OUTPUT = ROOT / "聚类智学竞品分析报告.docx"
ACCESS_DATE = "2026年9月7日"

FONT_REGULAR = r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf"
FONT_BOLD = r"C:\Windows\Fonts\Noto Sans SC Bold (TrueType).otf"
PIL_REGULAR = ImageFont.truetype(FONT_REGULAR, 28)
PIL_SMALL = ImageFont.truetype(FONT_REGULAR, 23)
PIL_TINY = ImageFont.truetype(FONT_REGULAR, 20)
PIL_BOLD = ImageFont.truetype(FONT_BOLD, 34)
PIL_BOLD_SMALL = ImageFont.truetype(FONT_BOLD, 24)

NAVY = "17365D"
BLUE = "2F75B5"
PALE_BLUE = "EAF2F8"
PALE_GRAY = "F5F7FA"
MID_GRAY = "667085"
LIGHT_BORDER = "D9D9D9"
GREEN = "2E7D32"
AMBER = "B26A00"
RED = "B42318"


weights = [15, 15, 15, 15, 15, 10, 8, 7]
dims = [
    "实验操控", "实验状态感知", "误区诊断", "启发式决策",
    "界面干预", "评估闭环", "内容扩展", "国内适配"
]

competitors = [
    {
        "name": "CodeCanvas",
        "subtitle": "LPU AI 算法可视化原型",
        "category": "AI 算法教学",
        "scores": [4, 3, 1, 2, 0, 2, 3, 1],
        "confidence": "中",
        "position": "面向印度高校计算机课程的 AI 算法可视化原型，公开页面展示代码编辑、执行轨迹、变量观察和语音 AI Tutor。",
        "flow": "选择模板或输入代码，运行仿真，逐行查看变量和数据结构变化，再由侧边 Tutor 解释当前步骤。",
        "strength": "代码、变量和画布在同一执行步骤上对齐，最接近本项目的“状态可见”方向。",
        "limit": "公开材料没有证明系统维护长期学生模型、诊断 K-Means 特定误区，或由 Tutor 主动暂停并改造实验。页面更接近产品原型，规模、定价和实际部署均未验证。",
        "lesson": "演示时必须让评委看到 AI 读取结构化实验状态，而不是只复述当前代码行。",
        "source": "https://lpu-code-viz.vercel.app/",
        "source_label": "CodeCanvas 产品页",
    },
    {
        "name": "StackVision",
        "subtitle": "代码执行可视化与 AI 解释",
        "category": "AI 算法教学",
        "scores": [4, 2, 1, 2, 0, 1, 3, 1],
        "confidence": "低",
        "position": "公开页面将算法执行、变量面板和 AI 逐步解释组合在一起，覆盖排序、栈、树和图等主题。",
        "flow": "进入实验，播放或单步运行算法，在画布旁查看变量，再读取 AI 对当前步骤的自然语言说明。",
        "strength": "展示了“执行轨迹驱动解释”比独立聊天窗口更自然，也验证了代码与画布同步的交互价值。",
        "limit": "站点访问和外部佐证有限；公开信息不足以验证个性化、知识追踪、误区分类、教师端和商业数据。",
        "lesson": "竞品已经覆盖“AI 解释每一步”，本项目应把差异落到诊断依据、教学动作和干预后的再评估。",
        "source": "https://stack-vision.tech/",
        "source_label": "StackVision 产品页",
    },
    {
        "name": "VizLearn",
        "subtitle": "交互式算法与 AI 课程",
        "category": "算法可视化",
        "scores": [5, 0, 2, 1, 0, 4, 5, 1],
        "confidence": "高",
        "position": "面向算法、人工智能与计算机系统的交互式课程平台，强调代码、画布和日志同步。",
        "flow": "学习者修改输入、拖动时间线、逐步执行，进入解释视图，完成预测后揭示类测验，并按技能维度查看掌握情况。",
        "strength": "自定义输入、时间轴、失败场景、预测题和技能分解形成了完整的主动学习体验；课程覆盖面广。",
        "limit": "公开功能主要由预编排逻辑驱动，未证明 AI Tutor 会读取当前轨迹、形成学生误区假设并控制实验。",
        "lesson": "应吸收其“先预测再揭示”和失败案例设计；如果 MVP 只有聊天能力，体验反而可能弱于这种无生成式 AI 的产品。",
        "source": "https://vizlearn.app/features/",
        "source_label": "VizLearn 功能页",
    },
    {
        "name": "VisuAlgo",
        "subtitle": "数据结构与算法可视化平台",
        "category": "算法可视化",
        "scores": [5, 0, 1, 1, 0, 4, 4, 2],
        "confidence": "高",
        "position": "由新加坡国立大学团队长期建设的自学式算法可视化平台，公开页面列出 24 个可视化模块、在线测验和中文界面。",
        "flow": "学习者观看电子讲义，使用自定义输入运行算法，调整播放速度，再进入训练模式完成自动生成和自动评分的题目。",
        "strength": "算法覆盖广、教学素材成熟、可自定义输入，并把可视化与训练测验连接起来。",
        "limit": "当前公开能力以预设动画和题目生成规则为主，尚未展示生成式 Tutor 对学习者操作的上下文诊断。",
        "lesson": "本项目不能只用“可视化算法”作为创新点，应证明状态协议、智能体决策和实验控制三者的联动。",
        "source": "https://visualgo.net/en",
        "source_label": "VisuAlgo 官方站点",
    },
    {
        "name": "K Means Explorable Explainer",
        "subtitle": "K Means 专题交互式解释器",
        "category": "算法可视化",
        "scores": [5, 0, 0, 0, 0, 0, 1, 1],
        "confidence": "高",
        "position": "围绕 K-Means 制作的交互式叙事与沙盒项目，获 VISxAI 2022 最佳作品。",
        "flow": "阅读者沿叙事理解算法，再在沙盒中调整参数和数据，直接观察聚类结果变化。",
        "strength": "把抽象算法转成可操作的解释对象，视觉叙事清晰，适合作为 K-Means 前端体验基准。",
        "limit": "属于单主题解释器，不包含账户、学习记录、教师端、学生模型和 AI 教学决策。",
        "lesson": "本项目的前端至少要达到专题解释器的直观性；AI 功能不能补偿基础交互质量不足。",
        "source": "https://content.ieeevis.org/year/2022/paper_w-visxai-2556.html",
        "source_label": "IEEE VISxAI 项目页",
    },
    {
        "name": "Kanaries K Means Playground",
        "subtitle": "逐轮聚类实验与指标检查",
        "category": "算法可视化",
        "scores": [5, 0, 0, 0, 0, 1, 2, 1],
        "confidence": "高",
        "position": "浏览器内运行的 K-Means 交互式实验页，提供数据预设、手工加点、k 值调整、单步迭代和惯性曲线。",
        "flow": "选择 blobs、moons 或 uneven 数据，调整 k，单步观察分配与中心更新，并检查 SSE 和实现一致性。",
        "strength": "对 K-Means 的迭代、局部最优、非凸数据和不同密度等关键问题给出可重复实验。",
        "limit": "没有教学智能体、学习者档案和教师端；反馈集中于算法输出，不判断学习者为何操作错误。",
        "lesson": "MVP 应覆盖弯月形、密度不均、异常值和初始化差异，否则无法形成有价值的认知冲突。",
        "source": "https://ml.kanaries.net/playground/kmeans",
        "source_label": "Kanaries K Means Playground",
    },
    {
        "name": "Khanmigo",
        "subtitle": "苏格拉底式 AI Tutor",
        "category": "智能辅导与虚拟实验",
        "scores": [1, 4, 3, 5, 1, 4, 5, 0],
        "confidence": "高",
        "position": "Khan Academy 的学生 Tutor 和教师助手，覆盖数学、科学、编程、人文与写作，强调通过追问引导而非直接给答案。",
        "flow": "学生在课程或练习中求助，Tutor 根据上下文追问和给提示；教师使用工具生成教学目标、量规和课堂材料，并查看学习摘要。",
        "strength": "启发式对话、内容库、学校管理和安全机制成熟。2026 年官方测试还探索了把近期练习、技能水平和先修进度提供给 Tutor。",
        "limit": "学生版面向美国个人或学校合作开放，国内直接部署受限；公开能力未体现对 K-Means 可视化对象的细粒度操控。",
        "lesson": "学生状态接入本身正在成为行业基线。本项目必须进一步证明状态如何触发实验动作和可测量的教学结果。",
        "source": "https://www.khanacademy.org/khanmigo",
        "source_label": "Khanmigo 官方页",
    },
    {
        "name": "Brilliant",
        "subtitle": "交互式 STEM 学习与 Koji Tutor",
        "category": "智能辅导与虚拟实验",
        "scores": [4, 3, 3, 4, 3, 4, 4, 1],
        "confidence": "高",
        "position": "面向个人学习者的数学、科学、计算机与数据课程平台，以交互解题、即时反馈和 Koji Tutor 为主要体验。",
        "flow": "学习者从可操作问题进入概念，提交步骤后获得定制反馈；Koji 可读取当前题目、交互元素和既有尝试，并用高亮或重排组件辅助讲解。",
        "strength": "官方帮助中心明确说明 Koji 能看见屏幕中的交互组件并操纵学习环境，已验证“交互状态进入 Tutor 上下文”和有限界面干预的产品可行性。",
        "limit": "公开材料仍未证明 Koji 会自主生成新的算法实验、维护可审计的长期误区模型，或围绕 K-Means 的中心、距离与分配执行专用干预；课程为平台预制内容，国内高校集成较弱。",
        "lesson": "Koji 把本项目的创新门槛显著抬高。项目不能只展示高亮或上下文讲解，必须证明诊断证据、算法专用动作、干预后再评估和教师可复核日志。",
        "source": "https://brilliant.org/help/features/how-does-koji-work/",
        "source_label": "Brilliant Koji 官方帮助页",
    },
    {
        "name": "Labster",
        "subtitle": "虚拟实验与课程管理",
        "category": "智能辅导与虚拟实验",
        "scores": [5, 1, 2, 2, 1, 4, 4, 2],
        "confidence": "高",
        "position": "面向高校和中学的虚拟科学实验平台，官方资料列出 300 多个仿真实验、自动评分、测验定制和 LMS 集成。",
        "flow": "教师在 LMS 中布置仿真实验，学生在情境中操作并答题，系统记录成绩与进度并同步至课程。",
        "strength": "证明了“在安全环境中反复实验”和“实验结果进入教学管理”具有成熟产品价值。",
        "limit": "学科集中于自然科学；公开页面的学习辅助主要依赖预设情境，未证明生成式智能体根据操作轨迹重组实验。效果数字多来自厂商汇总的研究或案例，应谨慎解释。",
        "lesson": "本项目需要教师端最小闭环，包括任务发布、轨迹回放、误区统计和实验结果导出。",
        "source": "https://www.labster.com/",
        "source_label": "Labster 官方页",
    },
    {
        "name": "头歌 EduCoder",
        "subtitle": "高校计算机实践教学平台",
        "category": "国内高校实践教学",
        "scores": [2, 2, 2, 1, 0, 4, 5, 5],
        "confidence": "中",
        "position": "面向高校工程教育的在线实践教学平台，以容器化实验、课程资源、自动评测、课程建设和教学管理为核心。",
        "flow": "教师组织课程和实践任务，学生进入容器完成代码或实验，系统自动判定结果并记录学习过程。",
        "strength": "国内高校适配、课程建设、实验环境和自动评测能力较强，具备工程教育落地基础。",
        "limit": "公开官网抓取不稳定，部分能力依据高校介绍和教学案例；目前没有充分公开证据表明其 AI 能读取 K-Means 可视化状态并执行教学干预。",
        "lesson": "本项目不必在通用云实验环境上正面竞争，应把可迁移的教学运行时和特定算法认知诊断做深。",
        "source": "https://www.educoder.net/welcome/",
        "source_label": "头歌平台入口",
    },
    {
        "name": "雨课堂",
        "subtitle": "AI 课程与课堂教学闭环",
        "category": "国内高校实践教学",
        "scores": [2, 3, 4, 3, 2, 5, 5, 5],
        "confidence": "高",
        "position": "国内高校智慧教学平台。2026 年更新日志列出 AI 备课助手、讲伴、智能体对话、选择题错因分析、截图问 AI 和教学工具发布。",
        "flow": "教师建设 AI 课程并组织课前、课中、课后活动，学生使用学伴和课程资源，系统沉淀作答、互动和进度数据。",
        "strength": "教师工作流、课堂数据、AI 课程和国内部署能力完整；讲伴已经支持语音问答与课堂操控。",
        "limit": "其操控对象主要是课堂和教学工具，公开资料没有证明能够理解 K-Means 每轮分配、中心移动和学生拖拽意图。",
        "lesson": "这是最需要正面回应的国内邻近竞品。差异应表述为学科实验运行时的细粒度状态与动作协议，而不是泛化的 AI 课程。",
        "source": "https://www.ykt.io/download",
        "source_label": "雨课堂更新日志",
    },
    {
        "name": "蓝桥云课",
        "subtitle": "在线计算机实验教学",
        "category": "国内高校实践教学",
        "scores": [2, 2, 1, 1, 0, 4, 5, 5],
        "confidence": "高",
        "position": "面向编程学习和高校实验教学的平台，提供在线环境、私有课程、课程包、实验报告和教学管理。",
        "flow": "教师开设实验课或选用课程包，学生启动云端环境完成任务，平台同步代码、生成报告并展示学习进度。",
        "strength": "高校教学流程、环境定制和课程包较成熟。官网称已为 843 所高校开通平台，并公开 3 万元每年起的付费课程包。",
        "limit": "核心价值是环境和资源供给，公开资料没有显示基于认知误区的 AI Tutor 或对可视化实验的自主干预。厂商披露的高校数量未作独立审计。",
        "lesson": "项目第一阶段可弱化通用云 IDE，优先证明传统实验平台没有提供的诊断和干预闭环。",
        "source": "https://www.lanqiao.cn/saas/school/",
        "source_label": "蓝桥云课高校方案",
    },
]

for c in competitors:
    c["total"] = round(sum(s * w / 5 for s, w in zip(c["scores"], weights)), 1)


sources = [
    ("CodeCanvas AI Algorithm Visualizer and Tutor", "CodeCanvas LPU prototype", "日期未标注", "https://lpu-code-viz.vercel.app/", "代码输入、执行轨迹、变量面板和语音 AI Tutor"),
    ("StackVision See Code Execute", "StackVision", "日期未标注", "https://stack-vision.tech/", "算法可视化和 AI 步骤解释；访问稳定性有限"),
    ("Features", "VizLearn", "2026", "https://vizlearn.app/features/", "自定义输入、时间轴、预测测验和技能维度"),
    ("Pricing", "VizLearn", "2026", "https://vizlearn.app/pricing/", "免费层和一次性付费方案"),
    ("VisuAlgo", "National University of Singapore team", "持续更新", "https://visualgo.net/en", "24 个模块、自定义输入、中文界面和在线测验"),
    ("K Means Clustering An Explorable Explainer", "IEEE VISxAI", "2022", "https://content.ieeevis.org/year/2022/paper_w-visxai-2556.html", "交互沙盒与 VISxAI 项目信息"),
    ("VISxAI 2022 Hall of Fame", "VISxAI", "2022", "https://visxai.io/2022.html", "最佳作品记录"),
    ("K Means Clustering Visualization", "Kanaries", "2026年访问", "https://ml.kanaries.net/playground/kmeans", "单步迭代、数据编辑、惯性和失败数据预设"),
    ("Meet Khanmigo", "Khan Academy", "持续更新", "https://www.khanacademy.org/khanmigo", "苏格拉底式 Tutor、教师工具和地区限制"),
    ("Khanmigo subscription features", "Khan Academy Help Center", "2025年3月13日更新", "https://support.khanacademy.org/hc/en-us/articles/25921448458893-What-features-are-available-in-the-Learner-Parent-and-Teacher-Khanmigo-subscription-plans", "个人方案和教师工具"),
    ("How Khan Academy Is Building a Better AI Tutor", "Khan Academy", "2026年5月", "https://blog.khanacademy.org/how-khan-academy-is-building-a-better-ai-tutor-our-most-recent-learnings/", "学习历史接入测试与效果改进"),
    ("The Smartest Way to Learn Data Analysis", "Brilliant", "2026年访问", "https://brilliant.org/data/", "交互问题、定制反馈和推荐"),
    ("Brilliant FAQ", "Brilliant", "2026年访问", "https://brilliant.org/faq/", "免费与付费能力、Koji Tutor"),
    ("How does Koji Brilliant's Tutor work", "Brilliant Help Center", "2026年9月1日更新", "https://brilliant.org/help/features/how-does-koji-work/", "Koji 读取交互元素、学习尝试并高亮或重排组件"),
    ("Is Brilliant worth it", "Brilliant", "2026年8月核价", "https://brilliant.org/resources/choosing-brilliant/is-brilliant-worth-it/", "美国区月付与年付价格"),
    ("Virtual Labs for Universities and High Schools", "Labster", "2026年访问", "https://www.labster.com/", "仿真实验、自动评分、LMS 集成和厂商效果数据"),
    ("What is Labster", "Labster Help Center", "2025年9月15日", "https://help.labster.com/en/articles/3905261-what-is-labster", "开放式调查、游戏化和应用机构"),
    ("头歌实践教学平台", "EduCoder", "2026年访问", "https://www.educoder.net/welcome/", "平台入口；抓取不稳定"),
    ("头歌虚拟仿真实验平台简介", "高校信息技术虚拟仿真教学实验中心", "2023年9月8日", "https://www.hip.edu.cn/zxkt/info/1113/1309.htm", "容器化实践、课程建设和自动化助教方向"),
    ("雨课堂功能升级日志", "雨课堂", "2026年6月17日更新", "https://www.ykt.io/download", "AI 课程、讲伴、错因分析和课堂操控"),
    ("江汉大学雨课堂智慧教学服务采购文件", "湖北省成套招标股份有限公司", "2026年1月", "https://www.hubeibidding.com/upload/20260105/695ba2f62ea11.pdf", "AI 课程管理和智能学伴使用趋势"),
    ("高校实验教学", "蓝桥云课", "2026年访问", "https://www.lanqiao.cn/saas/school/", "高校平台、课程包、教师后台和厂商披露覆盖"),
    ("在线实验", "蓝桥云课", "2026年访问", "https://www.lanqiao.cn/labs/", "环境启动、代码同步和实验报告"),
    ("Python Tutor Visual AI Help", "Python Tutor", "2026年访问", "https://pythontutor.com/index.html", "AI Tutor 读取代码、错误和执行可视化；逐步查看变量、对象和栈帧"),
    ("Runestone Author Guide", "Runestone Academy", "2026年访问", "https://runestone.academy/ns/books/published/authorguide/index.html", "ActiveCode、CodeLens、自动测评与交互式教材组件"),
    ("View Student Activity", "Runestone Academy", "2026年访问", "https://guide.runestone.academy/instructor-interface_view-student-activity.html", "教师看板、课程活动日志和 CSV 导出"),
    ("PhET Impact Report 2025", "University of Colorado Boulder PhET", "2026", "https://phet.colorado.edu/publications/PhET_Impact_Report_2025.pdf", "交互式仿真覆盖、开放教育与生成式 AI 可访问性方向"),
    ("Build interactive AI powered apps with Claude", "Anthropic", "2025年6月25日", "https://www.anthropic.com/news/build-artifacts", "Artifacts 可生成、运行和分享交互式 AI 应用"),
    ("Anthropic education report How educators use Claude", "Anthropic", "2025", "https://www.anthropic.com/news/anthropic-education-report-how-educators-use-claude", "教师使用 Artifacts 构建模拟、可视化和自动反馈工具"),
    ("Introduction to clustering", "Google for Developers", "2025年8月25日更新", "https://developers.google.com/machine-learning/clustering", "110 分钟聚类课程结构"),
    ("What is k means clustering", "Google for Developers", "2025年访问版本", "https://developers.google.com/machine-learning/clustering/kmeans/overview", "K-Means 过程、复杂度和初始化"),
    ("Operationalizing cognitive apprenticeship through generative AI pedagogical agents", "Computers and Education", "2026", "https://www.sciencedirect.com/science/article/pii/S0360131526001454", "仿真学习中的主动情境化智能体；53 名高中生研究"),
    ("From Explanation to Diagnosis", "Georgia Tech researchers", "2026年6月", "https://arxiv.org/abs/2606.02970", "面向误步意识的神经符号 AI coach 概念验证"),
    ("Human GenAI interaction for active learning in STEM education", "Computers and Education", "2025", "https://www.sciencedirect.com/science/article/abs/pii/S036013152500212X", "50 项研究的系统综述与五类交互"),
    ("Retrieval augmented generation for pedagogically aware educational AI", "Frontiers in Education", "2026", "https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2026.1896839/full", "学习者状态感知 RAG Tutor 架构"),
    ("人工智能加教育行动计划", "教育部等五部门", "2026年4月2日", "https://www.moe.gov.cn/srcsite/A16/s3342/202604/t20260410_1433240.html", "教育全要素融合、全过程贯通和安全要求"),
    ("关于加快推进教育数字化的意见", "教育部等九部门", "2025年4月15日", "https://www.moe.gov.cn/srcsite/A01/s7048/202504/t20250416_1187476.html", "应用导向、实践能力与可信可控"),
    ("生成式人工智能服务管理暂行办法", "国家互联网信息办公室等", "2023年7月", "https://www.cac.gov.cn/2023-07/13/c_1690898327029107.htm", "境内公众生成式 AI 服务治理边界"),
]


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_border(cell, color=LIGHT_BORDER, size="6"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = "w:" + edge
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:color"), color)


def set_cell_margins(cell, top=90, start=100, bottom=90, end=100):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn("w:" + m))
        if node is None:
            node = OxmlElement("w:" + m)
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_font(run, size=10.5, bold=False, color="000000", east="Noto Sans SC"):
    run.font.name = east
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("ascii", "hAnsi", "eastAsia"):
        rfonts.set(qn("w:" + attr), east)


def add_hyperlink(paragraph, text, url, color=BLUE):
    part = paragraph.part
    r_id = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    c = OxmlElement("w:color")
    c.set(qn("w:val"), color)
    r_pr.append(c)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    r_pr.append(u)
    rfonts = OxmlElement("w:rFonts")
    for attr in ("ascii", "hAnsi", "eastAsia"):
        rfonts.set(qn("w:" + attr), "Noto Sans SC")
    r_pr.append(rfonts)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "19")
    r_pr.append(sz)
    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = " PAGE "
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char1, instr_text, fld_char2])
    set_font(run, 9, color=MID_GRAY)


def add_toc(paragraph):
    run = paragraph.add_run()
    fld_char = OxmlElement("w:fldChar")
    fld_char.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-1" \\h \\z \\u '
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "在 Microsoft Word 中打开后可更新目录"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char, instr, separate, text, end])
    set_font(run, 10, color=MID_GRAY)


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    p.add_run(text)
    return p


def add_body(doc, text, bold_lead=None, after=5, first_indent=True):
    p = doc.add_paragraph(style="Body Text")
    if bold_lead and text.startswith(bold_lead):
        r1 = p.add_run(bold_lead)
        set_font(r1, 10.5, bold=True)
        r2 = p.add_run(text[len(bold_lead):])
        set_font(r2, 10.5)
    else:
        r = p.add_run(text)
        set_font(r, 10.5)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.3
    if first_indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    return p


def add_bullet(doc, text, level=0):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    r = p.add_run(text)
    set_font(r, 10.2)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.2
    return p


def style_table(table, header_fill=NAVY, font_size=9.2, shade=True):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for ri, row in enumerate(table.rows):
        if ri == 0:
            set_repeat_table_header(row)
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_border(cell)
            set_cell_margins(cell)
            if ri == 0:
                set_cell_shading(cell, header_fill)
            elif shade and ri % 2 == 0:
                set_cell_shading(cell, PALE_BLUE)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.05
                for run in p.runs:
                    set_font(run, font_size, bold=(ri == 0), color=("FFFFFF" if ri == 0 else "000000"))


def add_source_link(doc, label, url):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run("证据  ")
    set_font(r, 9.5, bold=True, color=MID_GRAY)
    add_hyperlink(p, label, url)
    r2 = p.add_run(f"  访问日期 {ACCESS_DATE}")
    set_font(r2, 9.5, color=MID_GRAY)


def make_charts():
    names = [c["name"] for c in competitors]
    arr = np.array([c["scores"] for c in competitors])

    cats = {
        "AI 算法教学": "#3B82F6",
        "算法可视化": "#14B8A6",
        "智能辅导与虚拟实验": "#F59E0B",
        "国内高校实践教学": "#8B5CF6",
    }
    canvas = Image.new("RGB", (1800, 1080), "white")
    d = ImageDraw.Draw(canvas)
    d.text((900, 38), "竞品定位图", font=PIL_BOLD, fill="#17365D", anchor="ma")
    left, top, right, bottom = 190, 120, 1660, 865
    d.rectangle((left, top, right, bottom), outline="#98A2B3", width=2)
    d.line((left + (right-left)/2, top, left + (right-left)/2, bottom), fill="#D0D5DD", width=2)
    d.line((left, top + (bottom-top)/2, right, top + (bottom-top)/2), fill="#D0D5DD", width=2)
    for tick in range(6):
        x = left + (right-left) * tick/5
        y = bottom - (bottom-top) * tick/5
        d.line((x, bottom, x, bottom+8), fill="#667085", width=2)
        d.line((left-8, y, left, y), fill="#667085", width=2)
        d.text((x, bottom+16), str(tick), font=PIL_TINY, fill="#475467", anchor="ma")
        d.text((left-18, y), str(tick), font=PIL_TINY, fill="#475467", anchor="rm")
    offsets = {
        "VizLearn": (14, -34), "VisuAlgo": (14, 14), "头歌 EduCoder": (14, -34),
        "蓝桥云课": (14, 14), "K Means Explorable Explainer": (-10, 20),
        "Kanaries K Means Playground": (-10, -42), "Khanmigo": (14, -34),
    }
    for c in competitors:
        x = c["scores"][0] * 0.7 + c["scores"][5] * 0.3
        y = np.mean(c["scores"][1:5])
        px = left + (right-left) * x/5.25
        py = bottom - (bottom-top) * y/5.25
        d.ellipse((px-11, py-11, px+11, py+11), fill=cats[c["category"]], outline="white", width=2)
        dx, dy = offsets.get(c["name"], (14, -30))
        anchor = "ra" if dx < 0 else "la"
        d.text((px+dx, py+dy), c["name"], font=PIL_TINY, fill="#101828", anchor=anchor)
    px = left + (right-left) * 4.8/5.25
    py = bottom - (bottom-top) * 4.8/5.25
    d.regular_polygon((px, py, 18), n_sides=5, rotation=-18, fill="#D92D20")
    d.text((px-8, py+26), "本项目目标态", font=PIL_BOLD_SMALL, fill="#B42318", anchor="ra")
    d.text(((left+right)//2, 925), "可视化实验深度", font=PIL_SMALL, fill="#344054", anchor="ma")
    d.multiline_text((55, (top+bottom)//2), "智\n能\n体\n教\n学\n闭\n环\n强\n度", font=PIL_TINY, fill="#344054", anchor="mm", align="center", spacing=2)
    lx, ly = 1050, 975
    for idx, (label, color) in enumerate(cats.items()):
        xx = lx + (idx % 2) * 330
        yy = ly + (idx // 2) * 42
        d.ellipse((xx, yy, xx+18, yy+18), fill=color)
        d.text((xx+27, yy+9), label, font=PIL_TINY, fill="#344054", anchor="lm")
    scatter = WORK / "positioning.png"
    canvas.save(scatter)

    canvas = Image.new("RGB", (1900, 1250), "white")
    d = ImageDraw.Draw(canvas)
    d.text((950, 38), "竞品能力热力矩阵", font=PIL_BOLD, fill="#17365D", anchor="ma")
    left, top = 420, 155
    cw, ch = 170, 76
    for j, label in enumerate(dims):
        x0 = left + j*cw
        d.rectangle((x0, top-ch, x0+cw, top), fill="#17365D", outline="#D9D9D9")
        d.text((x0+cw/2, top-ch/2), label, font=PIL_TINY, fill="white", anchor="mm")
    palette = ["#F7FBFF", "#DEEBF7", "#C6DBEF", "#9ECAE1", "#4292C6", "#08519C"]
    for i in range(arr.shape[0]):
        y0 = top + i*ch
        d.rectangle((40, y0, left, y0+ch), fill=("#F5F7FA" if i%2 else "white"), outline="#D9D9D9")
        d.text((left-15, y0+ch/2), names[i], font=PIL_TINY, fill="#101828", anchor="rm")
        for j in range(arr.shape[1]):
            x0 = left + j*cw
            val = int(arr[i, j])
            d.rectangle((x0, y0, x0+cw, y0+ch), fill=palette[val], outline="#D9D9D9")
            d.text((x0+cw/2, y0+ch/2), str(val), font=PIL_BOLD_SMALL, fill=("white" if val >= 4 else "#101828"), anchor="mm")
    d.text((950, 1190), "评分  0 表示公开材料未见证据  5 表示成熟能力", font=PIL_SMALL, fill="#475467", anchor="ma")
    heatmap = WORK / "heatmap.png"
    canvas.save(heatmap)

    canvas = Image.new("RGB", (1800, 950), "white")
    d = ImageDraw.Draw(canvas)
    d.text((900, 50), "教学智能体三级能力模型", font=PIL_BOLD, fill="#17365D", anchor="ma")
    levels = [
        (80, "一级  聊天式 AI 助教", "读取提问和课程资料\n生成讲解或答案\n主要动作是文本回复", "#EAF2F8", "#2F75B5"),
        (640, "二级  状态感知 Tutor", "读取练习记录和当前实验状态\n形成误区或知识状态假设\n选择提示与追问策略", "#FFF4E5", "#B26A00"),
        (1200, "三级  可执行教学智能体", "调用暂停 高亮 改参 造例等工具\n观察干预后的行为变化\n更新学生模型并进入下一轮", "#E8F5E9", "#2E7D32"),
    ]
    for x, title, body, fill, edge in levels:
        d.rounded_rectangle((x, 190, x+500, 690), radius=24, fill=fill, outline=edge, width=5)
        d.text((x+250, 275), title, font=PIL_BOLD_SMALL, fill=edge, anchor="mm")
        d.multiline_text((x+250, 470), body, font=PIL_SMALL, fill="#101828", anchor="mm", align="center", spacing=20)
    for x in (580, 1140):
        d.line((x-45, 440, x+30, 440), fill="#667085", width=6)
        d.polygon([(x+30, 440), (x+5, 425), (x+5, 455)], fill="#667085")
    d.text((900, 820), "本项目的可守创新位置在第三级  关键证据是可观察动作和干预后的再评估", font=PIL_SMALL, fill="#344054", anchor="ma")
    model = WORK / "three_levels.png"
    canvas.save(model)
    return scatter, heatmap, model


def configure_doc():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(1.8)
    sec.left_margin = Cm(2.1)
    sec.right_margin = Cm(2.1)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Noto Sans SC"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans SC")

    title = styles["Title"]
    title.font.name = "Noto Sans SC"
    title.font.size = Pt(26)
    title.font.bold = True
    title.font.color.rgb = RGBColor(0, 0, 0)
    title._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans SC")

    for level, size in ((1, 17), (2, 13.5), (3, 11.5)):
        st = styles[f"Heading {level}"]
        st.font.name = "Noto Sans SC"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor(0, 0, 0)
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans SC")
        st.paragraph_format.space_before = Pt(12 if level == 1 else 8)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.keep_with_next = True

    body = styles["Body Text"]
    body.font.name = "Noto Sans SC"
    body.font.size = Pt(10.5)
    body._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans SC")

    if "Caption Custom" not in styles:
        cap = styles.add_style("Caption Custom", WD_STYLE_TYPE.PARAGRAPH)
        cap.font.name = "Noto Sans SC"
        cap.font.size = Pt(9)
        cap.font.color.rgb = RGBColor.from_string(MID_GRAY)
        cap._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans SC")

    header = sec.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = header.add_run("聚类智学——认知驱动的聚类算法智能教学与可视化实验平台竞品分析报告")
    set_font(hr, 8.5, color=MID_GRAY)
    footer = sec.footer.paragraphs[0]
    add_page_number(footer)
    return doc


def add_cover(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(70)
    p.add_run("\n\n")
    t = doc.add_paragraph(style="Title")
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.add_run("聚类智学——认知驱动的聚类算法智能教学与可视化实验平台\n竞品分析报告")
    p_pr = t._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right", "between"):
        node = OxmlElement("w:" + edge)
        node.set(qn("w:val"), "nil")
        p_bdr.append(node)
    p_pr.append(p_bdr)
    s = doc.add_paragraph()
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = s.add_run("面向中国高校计算机与人工智能课程的大创答辩研究")
    set_font(r, 13, color=MID_GRAY)
    p2 = doc.add_paragraph()
    p2.paragraph_format.space_before = Pt(90)
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run("研究基准日  2026年9月7日\n目标读者  大学生创新创业训练计划评审专家")
    set_font(r2, 10.5, color=MID_GRAY)
    p3 = doc.add_paragraph()
    p3.paragraph_format.space_before = Pt(65)
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run("核心问题")
    set_font(r3, 11, bold=True, color=NAVY)
    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r4 = p4.add_run("当算法可视化和 AI 助教都已存在时\n本项目仍能提供什么可验证的新能力")
    set_font(r4, 15, bold=True)
    doc.add_page_break()


def add_profile(doc, c):
    add_heading(doc, c["name"], 2)
    meta = doc.add_paragraph()
    meta.paragraph_format.space_after = Pt(5)
    r = meta.add_run(f"{c['subtitle']}  |  {c['category']}  |  加权得分 {c['total']:.1f}  |  证据置信度 {c['confidence']}")
    set_font(r, 9.2, bold=True, color=NAVY)
    add_body(doc, "定位与流程  " + c["position"] + c["flow"], bold_lead="定位与流程  ", after=3)
    add_body(doc, "可取之处  " + c["strength"], bold_lead="可取之处  ", after=3)
    add_body(doc, "边界与证据  " + c["limit"], bold_lead="边界与证据  ", after=3)
    add_body(doc, "对本项目的启示  " + c["lesson"], bold_lead="对本项目的启示  ", after=2)
    add_source_link(doc, c["source_label"], c["source"])


def build_report():
    scatter, heatmap, model = make_charts()
    doc = configure_doc()
    add_cover(doc)

    add_heading(doc, "目录", 1)
    add_toc(doc.add_paragraph())
    doc.add_page_break()

    add_heading(doc, "一 执行摘要", 1)
    add_heading(doc, "核心结论", 2)
    add_body(doc, "公开证据表明，算法可视化、AI Tutor、学习状态跟踪和高校实验管理都已有成熟或快速发展的产品，但这些能力通常分散在不同平台。可视化产品擅长让学习者操控算法，却很少维护可供智能体使用的学生模型；AI Tutor 擅长追问和个性化提示，却通常无法操作具体算法实验；国内平台擅长课程建设、作业与教学数据，但公开材料尚未证明其能够围绕 K-Means 的每轮分配和中心移动进行细粒度诊断与干预。")
    add_body(doc, "因此，本项目最稳妥的创新表述不是“首次将 AI 用于算法教学”，而是构建一个面向算法实验的可执行教学运行时：系统把学生状态、实验状态和课程知识状态组织为结构化上下文，教学智能体据此识别误区，选择教学策略，并调用暂停、高亮、显示距离、修改参数、生成反例和追问等工具。干预后的操作和回答再次更新学生模型，形成可观察、可复核的闭环。")
    add_body(doc, "这项创新属于产品架构和教学机制的组合创新，而不是人工智能教育理论上的首次提出。2026 年已经出现生成式教学智能体在仿真学习中提供主动、情境化支架的研究，也有误步诊断和学习者状态感知 Tutor 的学术原型。大创答辩应把研究贡献限定为算法教学场景的状态协议、误区模型、动作工具集和可迁移实现，并用实际演示与学习效果验证支撑。")

    add_heading(doc, "答辩可直接使用的判断", 2)
    add_bullet(doc, "竞品已经证明交互式实验和启发式 AI 辅导分别有价值，本项目研究的是二者之间尚未打通的运行时闭环。")
    add_bullet(doc, "项目的最小创新证据不是聊天回答质量，而是 AI 能准确引用当前实验状态并执行一个改变学习条件的动作。")
    add_bullet(doc, "第一阶段围绕六种核心算法建设代表性误区：K-Means 的初始化与均值敏感性、层次聚类的链接准则、DBSCAN 的邻域与密度差异、GMM 的协方差与软分配、谱聚类的相似图，以及模糊 C-Means 的隶属度与模糊系数。")
    add_bullet(doc, "若没有轨迹记录、干预理由和干预后再评估，系统容易被评委归类为算法动画加通用聊天机器人。")

    add_heading(doc, "研究范围与证据边界", 2)
    add_body(doc, "本报告以 12 个产品作为统一计分样本，以 Google 聚类课程作为内容基准，并吸收用户提供的 19 产品扫描报告作为二次研究线索；Python Tutor、PhET、Runestone 和 Claude Artifacts 等补充对象均回溯官方来源，但不进入原 12 家排名。评分只反映与目标闭环的接近程度；未公开能力记为未验证，不等于不具备。")

    add_heading(doc, "二 项目能力基线", 1)
    add_body(doc, "项目第一阶段的对象是聚类算法交互式教学实验室。学生可以编辑数据、选择六种核心算法、调整算法专属参数、查看关键阶段，并对比标签、中心、层次树、密度邻域、软隶属度、相似图和评价指标。教学流程采用预测、实验、解释、比较、挑战和反思的顺序。")
    add_heading(doc, "状态与动作模型", 2)
    table = doc.add_table(rows=1, cols=4)
    hdr = table.rows[0].cells
    for i, v in enumerate(["组成", "最低字段", "用途", "MVP 证据"]):
        hdr[i].text = v
    rows = [
        ("学生状态", "已掌握概念 误区假设 尝试次数 最近回答", "决定提示深度和追问方式", "干预前后状态变化可追溯"),
        ("实验状态", "数据点 中心 k 值 当前阶段 距离 SSE 操作历史", "让 Tutor 理解学习者正在看什么和做什么", "AI 回答能准确引用当前对象"),
        ("知识状态", "概念先修 规则 典型失败案例 评价标准", "约束解释和诊断，减少凭空生成", "提示能够对应课程知识点"),
        ("教学动作", "暂停 高亮 聚焦 显距 改参 造例 提问 记录", "把诊断转化为可观察干预", "动作调用、理由和结果均有日志"),
    ]
    for row in rows:
        cells = table.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    widths = [2.1, 4.2, 4.0, 4.0]
    for row in table.rows:
        for i, w in enumerate(widths): row.cells[i].width = Cm(w)
    style_table(table, font_size=8.5)

    add_heading(doc, "产品是否成立的四项证据", 2)
    add_bullet(doc, "状态正确性  教学智能体能够说出当前迭代、中心位置、关键距离和学生刚才的操作。")
    add_bullet(doc, "诊断可解释性  系统将操作映射到明确误区，并展示证据，而不是仅依据一句自然语言猜测。")
    add_bullet(doc, "动作有效性  系统调用的实验工具改变了学习条件，学生能在同一界面观察变化。")
    add_bullet(doc, "闭环可评估性  系统记录干预前后的预测、操作和回答，用于判断误区是否缓解。")

    add_heading(doc, "三 评价方法", 1)
    add_body(doc, "八个维度均采用 0 至 5 分。0 表示公开资料未见该能力，1 表示仅有静态或非常有限的相关功能，3 表示已有可用闭环，5 表示能力成熟且有产品或研究证据。加权总分用于辅助排序，不替代逐项分析。")
    t2 = doc.add_table(rows=1, cols=3)
    for i, v in enumerate(["评价维度", "权重", "五分判据"]): t2.rows[0].cells[i].text = v
    criteria = [
        ("可视化实验与直接操控", "15%", "可自由改变数据或参数，逐步观察内部状态和失败情形"),
        ("智能体感知实验状态", "15%", "AI 使用结构化实时实验状态，而非只读取聊天文本"),
        ("学生行为与知识状态诊断", "15%", "根据轨迹和回答更新知识状态并指出具体误区"),
        ("启发式教学决策", "15%", "根据诊断选择追问、提示、反例或反思策略"),
        ("智能体执行界面干预", "15%", "AI 可调用实验工具并改变可视化环境"),
        ("评估与个性化闭环", "10%", "干预后再评估并将结果用于后续路径"),
        ("内容和算法扩展", "8%", "教学运行时可复用于多个算法或课程"),
        ("国内高校部署与管理", "7%", "支持中文、教师端、班级数据和合规部署"),
    ]
    for r in criteria:
        cells = t2.add_row().cells
        for i, v in enumerate(r): cells[i].text = v
    for row in t2.rows:
        row.cells[0].width = Cm(4.0); row.cells[1].width = Cm(1.6); row.cells[2].width = Cm(8.7)
    style_table(t2, font_size=8.8)
    doc.add_page_break()

    add_heading(doc, "四 竞品格局", 1)
    add_body(doc, "定位图将实验操控、评估闭环综合为横轴，将实验状态感知、误区诊断、教学决策和界面干预综合为纵轴。星形表示本项目计划达到的目标态，不代表已经完成。图中位置依据公开证据评分。")
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(scatter), width=Inches(6.45))
    cp = doc.add_paragraph("图一 竞品在可视化实验深度和智能体教学闭环上的位置", style="Caption Custom"); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_heading(doc, "市场结构判断", 2)
    add_bullet(doc, "左上区域由 Khanmigo 等 Tutor 型产品主导，教学策略较强但缺少算法实验操控。")
    add_bullet(doc, "右下区域由 VizLearn、VisuAlgo 和 K-Means 专题工具主导，实验可视化较强但缺少生成式诊断。")
    add_bullet(doc, "国内平台在教学管理和数据沉淀上占优，其中雨课堂最接近完整 AI 教学流程，但其公开操控对象仍以课堂和通用教学工具为主。")
    add_bullet(doc, "右上区域不是理论空白。研究原型已在仿真式学习中探索情境化智能体，因此本项目需要用工程闭环和算法场景证据建立差异。")
    doc.add_page_break()

    add_heading(doc, "补充扫描的邻近与替代竞品", 2)
    add_body(doc, "下表整合补充报告中最可能改变项目判断的对象。它们不替换原 12 家竞品，也不参与加权排名；作用是检验哪些能力已被市场实现，并识别通用工具对项目的替代威胁。")
    adjacent = doc.add_table(rows=1, cols=5)
    for i, v in enumerate(["对象", "已验证能力", "耦合判断", "仍缺少的闭环", "对本项目的影响"]): adjacent.rows[0].cells[i].text = v
    adjacent_rows = [
        ("Brilliant Koji", "读取题目、交互元素和既有尝试；高亮或重排组件", "接近 L4", "未验证主动生成算法实验和长期误区状态", "“看见并操作组件”不能再作为独立创新点"),
        ("Python Tutor", "读取代码、错误和执行可视化；逐步展示变量与栈帧", "L3", "未验证主动驱动可视化或形成课程级评估", "状态感知解释已有成熟先例"),
        ("PhET", "高自由度参数仿真、多表征与探究式操作", "本体 L0", "缺内置个性化 Tutor 和学生模型", "交互质量应达到可预测、可试错、可重复"),
        ("Runestone", "ActiveCode、CodeLens、测评、行为日志和教师看板", "本体 L0", "缺基于轨迹的生成式误区诊断", "教师闭环和行为记录不应后置"),
        ("Claude Artifacts", "按提示生成并运行交互式应用、模拟和可视化", "形态接近 L4", "缺稳定课程路径、统一学生模型和可审计教学策略", "通用生成能力会快速商品化"),
        ("Math Academy 与国内学习机", "知识图谱、错因诊断、自适应排程和多模态作答感知", "多为 L2 至 L3", "缺算法实验对象级的可执行干预", "学生模型应连接实验动作，而非停留在推题"),
    ]
    for row in adjacent_rows:
        cells = adjacent.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    widths = [2.6, 4.3, 2.0, 4.2, 4.3]
    for row in adjacent.rows:
        for i, w in enumerate(widths): row.cells[i].width = Cm(w)
    style_table(adjacent, font_size=7.6)
    add_heading(doc, "耦合分级与本报告三级模型的对应", 2)
    add_body(doc, "补充报告的 L1 至 L5 分级适合作为市场扫描语言：L1 为独立聊天，L2 为知道当前课程，L3 为读取实验状态，L4 为根据操作实施针对性干预，L5 为主动控制或生成实验并依据认知状态持续调节。本报告的三级模型则用于产品验收：聊天式 AI 助教大致覆盖 L1 至 L2，状态感知 Tutor 对应 L3 至 L4，可执行教学智能体以可审计的 L4 能力为最低门槛，并以 L5 作为演进目标。公开样本中尚未验证完整 L5 产品，但这只表示“本轮未证实”，不构成全球不存在的断言。")
    doc.add_page_break()

    add_heading(doc, "五 重点竞品拆解", 1)
    for i, c in enumerate(competitors):
        add_profile(doc, c)
        if i % 2 == 1 and i != len(competitors) - 1:
            doc.add_page_break()
    doc.add_page_break()

    add_heading(doc, "六 竞品能力矩阵", 1)
    add_body(doc, "热力矩阵显示，各产品通常只覆盖目标闭环的一部分。评分中的 0 表示公开材料未见证据，不作能力不存在的断言。")
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(heatmap), width=Inches(6.55))
    cp = doc.add_paragraph("图二 十二家竞品八维能力评分", style="Caption Custom"); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    totals = doc.add_table(rows=1, cols=4)
    for i, v in enumerate(["排序", "产品", "总分", "解释"]): totals.rows[0].cells[i].text = v
    ordered = sorted(competitors, key=lambda x: x["total"], reverse=True)
    for idx, c in enumerate(ordered, 1):
        cells = totals.add_row().cells
        cells[0].text = str(idx); cells[1].text = c["name"]; cells[2].text = f"{c['total']:.1f}"
        if c["scores"][4] == 0:
            cells[3].text = "综合能力较完整，但未见可执行实验干预"
        elif c["scores"][1] >= 3 and c["scores"][3] >= 3:
            cells[3].text = "状态或教学能力较强，实验控制仍有限"
        else:
            cells[3].text = "在可视化、内容或高校管理单项上形成优势"
    for row in totals.rows:
        row.cells[0].width = Cm(1.3); row.cells[1].width = Cm(4.0); row.cells[2].width = Cm(1.6); row.cells[3].width = Cm(7.4)
    style_table(totals, font_size=8.4)
    add_body(doc, "雨课堂得分最高，不表示其已经实现本项目目标。它的高分来自国内高校部署、教学数据、评估和 AI 课程能力；公开证据中的“操控”主要是授课和课堂工具。Brilliant 与 Khanmigo 的优势来自 Tutor 和个性化学习。可视化类产品在实验操控维度领先，却在智能体相关维度形成明显缺口。", first_indent=False)
    doc.add_page_break()

    add_heading(doc, "七 典型学习流程对比", 1)
    t3 = doc.add_table(rows=1, cols=6)
    for i, v in enumerate(["流程", "输入", "系统理解", "反馈", "可执行动作", "主要缺口"]): t3.rows[0].cells[i].text = v
    journeys = [
        ("算法动画", "参数或预设数据", "算法运行状态", "动画和文字说明", "播放 单步 重置", "不知道学生是否理解"),
        ("在线实验平台", "代码 作业 报告", "提交结果和进度", "评测结果 教师反馈", "运行 判题 记录", "难以识别概念误区"),
        ("通用 AI Tutor", "问题 回答 学习历史", "对话和部分知识状态", "追问 提示 解释", "主要为文本动作", "无法改变当前算法实验"),
        ("本项目目标态", "预测 操作 回答 实验状态", "学生 实验 知识三类状态", "诊断 教学决策 反思", "暂停 高亮 显距 改参 造例", "需要用 MVP 证明准确性与效果"),
    ]
    for row in journeys:
        cells = t3.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    widths = [2.1, 2.7, 3.1, 2.7, 3.0, 3.4]
    for row in t3.rows:
        for i, w in enumerate(widths): row.cells[i].width = Cm(w)
    style_table(t3, font_size=8.1)
    add_heading(doc, "关键差异发生在诊断之后", 2)
    add_body(doc, "普通动画在学生点击下一步后继续播放，通用 Tutor 在学生提问后继续对话。本项目需要在发现误区后改变实验：例如学生认为中心会移动到最密集的点时，系统暂停更新，显示簇内各点坐标和均值，允许学生先拖动到预测位置，再播放真实更新。动作本身构成教学证据。")
    add_body(doc, "这也决定了后端接口的优先级。模型供应商、联网搜索和大规模 RAG 都不是第一阶段最关键的能力。优先级更高的是稳定的实验状态快照、有限且可审计的动作集合、误区规则和干预后测。")
    doc.add_page_break()

    add_heading(doc, "八 竞争空白与创新性论证", 1)
    add_heading(doc, "可守的创新主张", 2)
    add_body(doc, "可守的创新是把多算法误区模型、算法专属实验状态、统一且受约束的动作协议、干预后评估和教师复核整合到同一教学运行时，而不是单独宣称组件操控、状态解释或交互生成。")
    add_heading(doc, "不应使用的表述", 2)
    add_bullet(doc, "不要宣称首次使用 AI 教授算法、读取或操纵交互界面、生成交互实验。Koji、Python Tutor 和 Claude Artifacts 已分别覆盖这些单项能力。")
    add_bullet(doc, "不要宣称首次把 AI 与仿真结合。2026 年已有主动、情境化生成式教学智能体用于仿真学习的研究。")
    add_bullet(doc, "不要宣称国内平台都没有 AI。雨课堂已公开 AI 课程、智能学伴、讲伴、错因分析和智能体发布能力。")
    add_bullet(doc, "不要把规划能力写成实现成果。未完成的知识追踪、联网检索和扩展算法等深交互应明确列为后续阶段。")

    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(model), width=Inches(5.8))
    cp = doc.add_paragraph("图三 教学智能体三级能力模型", style="Caption Custom"); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_heading(doc, "三级能力的验收分界", 2)
    add_body(doc, "如果 AI 只能回答“下一步会重新计算中心”，系统仍停留在一级。如果 AI 能指出“你刚把点分给了更远的中心”，但只能用文字提示，属于二级。只有当系统能高亮相关点和两个中心、显示距离、暂停流程并要求学生重新判断，再根据答案更新误区状态时，才达到本项目希望验证的第三级。")
    add_heading(doc, "九 学术前沿与反证结果", 1)
    add_body(doc, "专项检索没有支持“该方向完全空白”的结论，反而发现了多个相邻研究。这些研究提高了项目的理论可信度，同时要求项目谨慎限定创新范围。")
    findings = [
        ("仿真中的主动教学智能体", "Computers and Education 2026 年论文比较主动、情境化的认知学徒制智能体与被动问答智能体。研究收集 53 名高中生的对话、仿真操作和智能体推理记录，发现智能体能够随对话适应，但也可能忽略学习者的观察困难。", "https://www.sciencedirect.com/science/article/pii/S0360131526001454"),
        ("从解释走向误步诊断", "Georgia Tech 团队的 Ivy 概念验证把错误回答映射到错误信念、知识位置、误区类型和针对性支架。这说明“误区诊断”本身不是新的，但在交互式 K-Means 实验中的状态证据和动作映射仍可形成具体贡献。", "https://arxiv.org/abs/2606.02970"),
        ("学习者状态感知 Tutor", "Frontiers in Education 2026 年研究提出循环运行时，将学习者状态更新、检索、教学模式选择、边界检查和状态持久化连接起来。该架构与本项目的教学运行时相近，报告因此把创新点收窄到实验状态和可执行动作。", "https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2026.1896839/full"),
        ("主动学习中的风险", "2025 年系统综述归纳了 50 项 STEM 教育研究，指出生成式 AI 常被用于辅导、共创、处理、教练和模拟，同时受可靠性、偏差、隐私和领域适配限制。", "https://www.sciencedirect.com/science/article/abs/pii/S036013152500212X"),
    ]
    for title, body, url in findings:
        add_heading(doc, title, 2)
        add_body(doc, body)
        add_source_link(doc, "查看研究来源", url)
    add_heading(doc, "研究定位", 2)
    add_body(doc, "项目应定位为已有智能辅导和可视化学习研究在聚类算法教学中的工程化组合与可验证扩展。可发表或可申报的贡献可能来自三处：跨算法家族的可计算误区模型，统一教学动作协议与算法专属可视化组件之间的适配机制，以及对操作轨迹驱动干预效果的实验评估。")

    add_heading(doc, "十 风险与答辩反方质疑", 1)
    risk = doc.add_table(rows=1, cols=4)
    for i, v in enumerate(["评委质疑", "风险", "回应依据", "必须准备的证据"]): risk.rows[0].cells[i].text = v
    risk_rows = [
        ("竞品已有相邻能力", "高", "本项目聚焦跨算法误区、统一动作协议与再评估", "状态证据 动作日志 后测"),
        ("已有雨课堂和头歌为何还要做", "高", "通用平台解决课程管理与实验环境，本项目聚焦算法认知诊断", "同一误区在通用平台和本项目中的流程对比"),
        ("AI 诊断错了怎么办", "高", "规则约束 模型置信度 教师可回看 可撤销动作", "至少 30 条误区测试样例和失败处理"),
        ("多算法首版范围过大", "高", "六种核心算法共享统一运行时，扩展算法只做比较层", "算法适配契约、分层验收和核心路径测试"),
        ("学习效果如何证明", "高", "比较无 AI 有文字 Tutor 有可执行 Tutor 三种条件", "前后测 任务完成率 错误修正次数与访谈"),
        ("调用大模型是否涉及隐私", "中", "最小化采集 匿名标识 脱敏日志 明确保存周期", "数据字典 同意流程 删除机制和模型调用边界"),
        ("模型成本和延迟是否可控", "中", "有限动作空间 规则先行 缓存知识 检索后调用", "单次干预延迟和调用成本记录"),
    ]
    for row in risk_rows:
        cells = risk.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    widths = [4.0, 1.2, 5.1, 5.1]
    for row in risk.rows:
        for i, w in enumerate(widths): row.cells[i].width = Cm(w)
    style_table(risk, font_size=7.7)
    add_heading(doc, "可靠性底线", 2)
    add_body(doc, "智能体不得直接修改核心算法结果。算法状态由确定性仿真器计算，模型只能读取状态、选择已注册动作和生成教学语言。涉及改参和生成数据的动作需要参数校验与撤销入口。系统应保留模型输入摘要、动作、理由、执行结果和学生反馈，便于教师复核。")
    doc.add_page_break()

    add_heading(doc, "十一 第一阶段 MVP 优先级", 1)
    mvp = doc.add_table(rows=1, cols=5)
    for i, v in enumerate(["优先级", "能力", "最低实现", "验收方式", "不纳入首轮"]): mvp.rows[0].cells[i].text = v
    mvp_rows = [
        ("P0", "六类算法分层确定性运行时", "统一输入输出；K-Means、DBSCAN、层次聚类输出完整逐步帧，GMM、谱聚类、模糊 C-Means 输出关键阶段快照", "固定数据集与参考实现、单元测试结果一致", "高维数据和扩展算法等深动画"),
        ("P0", "实验状态协议", "每一步输出对象 状态 事件和历史", "AI 能准确引用五类状态字段", "复杂跨课程标准"),
        ("P0", "三类误区诊断", "初始化依赖 非凸数据 异常值", "人工标注用例准确识别并给出证据", "开放域自动诊断"),
        ("P0", "可执行教学动作", "暂停 高亮 显距 改参 造例 提问", "动作白名单 可撤销 有日志", "任意 UI 生成"),
        ("P1", "预测与干预后测", "每个误区一组预测题和反思题", "记录前后答案并更新状态", "完整知识追踪模型"),
        ("P1", "教师观察页", "轨迹回放 误区列表 干预记录", "教师能复盘一次完整会话", "复杂教务管理"),
        ("P2", "RAG 与联网拓展", "只检索审核后的课程材料", "回答附出处且不影响仿真结果", "自动抓取海量网页"),
        ("P2", "扩展算法比较", "接入 MiniBatch K-Means、OPTICS、HDBSCAN、Mean Shift、BIRCH 与 Affinity Propagation", "复用运行时并完成结果对比", "扩展算法等深逐步动画"),
    ]
    for row in mvp_rows:
        cells = mvp.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    widths = [1.3, 3.0, 5.2, 4.0, 3.4]
    for row in mvp.rows:
        for i, w in enumerate(widths): row.cells[i].width = Cm(w)
    style_table(mvp, font_size=7.9)
    add_heading(doc, "必须形成的演示闭环", 2)
    add_body(doc, "建议现场演示非凸数据误区。学生先预测 K-Means 能否分开两条弯月形数据，再运行算法。智能体读取错误预测和当前分配，暂停实验并高亮被错误切割的区域，询问最近中心规则为什么会产生直线边界。随后系统切换到对比数据或提示 DBSCAN 思路，最后要求学生重新描述 K-Means 的适用条件。整段演示应保留状态、诊断、动作和反思记录。")
    add_heading(doc, "应避免的同质化投入", 2)
    add_bullet(doc, "不要优先开发通用聊天、头像、语音合成和复杂首页，这些功能不能证明教学创新。")
    add_bullet(doc, "不要首轮建设通用云 IDE 和大规模课程市场，头歌与蓝桥云课已经具备明显先发优势。")
    add_bullet(doc, "不要让大模型生成任何聚类算法的数值结果、标签、隶属度或评价指标，确定性计算应由算法运行时完成。")
    add_bullet(doc, "不要把联网搜索作为核心演示，它与实验状态闭环的关系较弱，也增加事实错误风险。")
    doc.add_page_break()

    add_heading(doc, "十二 评估方案", 1)
    add_heading(doc, "功能评估", 2)
    add_bullet(doc, "状态一致性  随机生成 100 组操作序列，比较前端状态、后端快照和算法结果。")
    add_bullet(doc, "诊断准确性  由教师设计至少 30 个带标签的操作轨迹，报告准确率、召回率和无法判断比例。")
    add_bullet(doc, "动作安全性  对每个动作检查参数、权限、撤销、日志和异常恢复。")
    add_bullet(doc, "教学语言质量  检查是否泄露答案、是否引用当前状态、是否提出可作答的问题。")
    add_heading(doc, "学习效果初步实验", 2)
    add_body(doc, "若样本条件允许，可把学生随机分为算法可视化组、可视化加文字 Tutor 组和可执行 Tutor 组。三组使用相同知识点、时间和前后测。主要指标为概念题增益、迁移题表现、误区修正次数和任务完成时间；次要指标为认知负荷、信任和主观帮助度。小样本结果只报告描述性统计和置信区间，不夸大因果结论。")
    add_heading(doc, "成功标准", 2)
    success = doc.add_table(rows=1, cols=3)
    for i, v in enumerate(["层次", "最低成功标准", "答辩证据"]): success.rows[0].cells[i].text = v
    success_rows = [
        ("系统", "状态快照与可视化一致，动作成功率达到预设测试标准", "自动化测试报告和日志"),
        ("教学", "三类误区均能完成诊断 干预 再评估", "三段完整会话回放"),
        ("用户", "学生能说出干预前后理解变化，教师能解释诊断依据", "访谈摘录和问卷结果"),
        ("扩展", "六种核心算法复用状态与动作接口，扩展算法进入比较层", "接口映射、多算法演示和契约测试"),
    ]
    for row in success_rows:
        cells = success.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    for row in success.rows:
        row.cells[0].width = Cm(2.3); row.cells[1].width = Cm(7.0); row.cells[2].width = Cm(5.0)
    style_table(success, font_size=8.8)
    doc.add_page_break()

    add_heading(doc, "十三 国内落地与合规要求", 1)
    add_body(doc, "教育部 2026 年人工智能加教育行动计划强调智能技术与教育全要素融合、全过程贯通和全场景覆盖，同时要求应用普惠、安全和高效。2025 年关于教育数字化的意见还强调应用导向、实践能力和可信可控。项目的实验闭环与这些方向一致，但不能用政策方向替代真实教学效果。")
    add_heading(doc, "数据与模型边界", 2)
    add_bullet(doc, "只收集实现诊断所需的操作事件、回答和匿名学习标识，不默认采集无关个人信息。")
    add_bullet(doc, "课程教师可查看学生轨迹，模型供应商只接收脱敏后的必要上下文。")
    add_bullet(doc, "建立明确的保存周期、删除入口和导出机制；研究性数据另行取得知情同意。")
    add_bullet(doc, "对外提供生成式 AI 服务时，需进一步核对适用的备案、内容安全和个人信息保护要求。")
    add_source_link(doc, "教育部人工智能加教育行动计划", "https://www.moe.gov.cn/srcsite/A16/s3342/202604/t20260410_1433240.html")
    add_source_link(doc, "生成式人工智能服务管理暂行办法", "https://www.cac.gov.cn/2023-07/13/c_1690898327029107.htm")
    add_heading(doc, "高校应用路径", 2)
    add_body(doc, "第一阶段适合作为课程补充实验或课堂演示工具，而不是替代学校 LMS。系统先支持教师创建班级邀请码、布置一个实验、查看误区统计和导出结果。后续再评估与雨课堂、Moodle 或学校统一身份系统集成。这样可以把研发资源集中到差异化教学运行时。")
    doc.add_page_break()

    add_heading(doc, "十四 答辩陈述与结论", 1)
    add_heading(doc, "九十秒陈述稿", 2)
    add_body(doc, "我们对 12 个国内外产品进行统一评分，并补充核验了 Python Tutor、PhET、Runestone 和 Claude Artifacts 等邻近形态。VisuAlgo、VizLearn 和 K-Means 专题工具能把算法过程展示得很清楚，但通常不知道学生为什么做出某个操作。Brilliant Koji 已能读取并操纵课程交互组件，Python Tutor 也能读取代码与执行可视化；这说明状态感知和有限界面干预已经出现，项目不能把简单叠加 AI 与动画当作创新。")
    add_body(doc, "本项目以六种核心聚类算法及其对比实验为验证范围，建立学生状态、实验状态和知识状态统一的教学运行时。智能体发现误区后，可以暂停实验、高亮对象、显示距离、修改参数、生成反例并继续追问。学生的新操作会再次进入状态模型，因此整个教学过程可以记录和评估。我们的创新不在于简单叠加 AI 和动画，而在于让诊断产生可执行教学动作，并用干预后的行为验证教学是否有效。")
    add_heading(doc, "一句话项目定位", 2)
    add_body(doc, "面向计算机算法课程的可执行教学智能体平台，以结构化实验状态驱动误区诊断、可视化干预和持续评估。", first_indent=False)
    add_heading(doc, "最终判断", 2)
    add_body(doc, "项目方向仍有明确的组合创新空间，但时间窗口比原判断更窄。2026 年产品和研究已经在交互组件感知、误区诊断、AI 课程、交互应用生成和仿真式教学上前进。项目能否成立，取决于团队是否在第一阶段交付一个可复现的完整闭环，而不是功能清单。只要六种核心算法中的代表性实验能稳定展示状态感知、算法专用诊断证据、统一受约束工具调用和干预后再评估，便足以形成有说服力的大创阶段成果。")
    doc.add_page_break()

    add_heading(doc, "附录一 Google 聚类课程内容基准", 1)
    add_body(doc, "Google for Developers 的聚类课程总时长约 110 分钟，覆盖聚类概览、相似度、K-Means、聚类结果评估和用于聚类的神经网络。其 K-Means 内容明确讨论初始化随机性、局部结果、异常值、不同密度、手动选择 k 和评估指标。这些内容构成 MVP 的最低知识完整性基准。")
    baseline = doc.add_table(rows=1, cols=3)
    for i, v in enumerate(["知识点", "Google 基准内容", "本项目交互要求"]): baseline.rows[0].cells[i].text = v
    baseline_rows = [
        ("分配与更新", "最近中心分配 计算均值 重复至稳定", "逐步显示距离 分配和中心轨迹"),
        ("初始化", "随机初始中心会产生不同结果", "允许拖动中心 对比多次运行和 K Means++"),
        ("选择 k", "惯性与肘部方法", "同步绘制 SSE 并解释不能只取最小值"),
        ("失败情形", "不同密度 大小 异常值 非球形", "预设可操作反例并引导预测"),
        ("评估", "簇规模 幅度 下游表现 相似度", "从二维直觉过渡到评价限制"),
    ]
    for row in baseline_rows:
        cells = baseline.add_row().cells
        for i, v in enumerate(row): cells[i].text = v
    for row in baseline.rows:
        row.cells[0].width = Cm(2.6); row.cells[1].width = Cm(5.7); row.cells[2].width = Cm(6.0)
    style_table(baseline, font_size=8.8)
    add_source_link(doc, "Google 聚类课程", "https://developers.google.com/machine-learning/clustering")
    doc.add_page_break()

    add_heading(doc, "附录二 来源与访问记录", 1)
    add_body(doc, "以下来源支持报告中的产品功能、价格、研究结论和政策判断。产品网页会持续更新，涉及定价和开放地区的信息应在正式提交或采购前再次核验。", first_indent=False)
    for idx, (title, publisher, pubdate, url, support) in enumerate(sources, 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.left_indent = Cm(0.35)
        p.paragraph_format.first_line_indent = Cm(-0.35)
        r = p.add_run(f"{idx}. {title}  ")
        set_font(r, 9.1, bold=True)
        r2 = p.add_run(f"{publisher}  {pubdate}  支持内容  {support}  ")
        set_font(r2, 9.1)
        add_hyperlink(p, "访问来源", url)
        r3 = p.add_run(f"  访问日期 {ACCESS_DATE}")
        set_font(r3, 9.1, color=MID_GRAY)

    doc.add_page_break()
    add_heading(doc, "附录三 评分明细", 1)
    detail = doc.add_table(rows=1, cols=10)
    headers = ["产品"] + dims + ["总分"]
    for i, h in enumerate(headers): detail.rows[0].cells[i].text = h
    for c in competitors:
        cells = detail.add_row().cells
        cells[0].text = c["name"]
        for i, s in enumerate(c["scores"], 1): cells[i].text = str(s)
        cells[9].text = f"{c['total']:.1f}"
    for row in detail.rows:
        row.cells[0].width = Cm(3.2)
        for i in range(1, 9): row.cells[i].width = Cm(1.15)
        row.cells[9].width = Cm(1.4)
    style_table(detail, font_size=7.4)
    add_body(doc, "评分公式  各维度得分除以 5 后乘以该维度权重，再求和得到百分制总分。评分依据为公开材料，不能替代登录后的完整产品测试。", first_indent=False)

    props = doc.core_properties
    props.title = "聚类智学——认知驱动的聚类算法智能教学与可视化实验平台竞品分析报告"
    props.subject = "大创项目竞品分析与创新性论证"
    props.author = "项目组"
    props.keywords = "聚类智学 聚类算法 智能教学 AI Tutor 算法可视化 竞品分析"
    props.comments = "基于截至2026年9月7日可公开核验资料"
    doc.save(OUTPUT)

    md = ["# 聚类智学——认知驱动的聚类算法智能教学与可视化实验平台竞品分析报告", "", "研究基准日：2026年9月7日", "", "## 核心结论", "", "公开证据显示，算法可视化、AI Tutor、学习状态跟踪和高校实验管理已经分别成熟，但通常分散在不同产品。项目最稳妥的创新主张是面向算法实验的状态协议、误区诊断、可执行教学动作和干预后再评估闭环。", "", "## 竞品评分", ""]
    md.append("| 产品 | 类别 | 总分 | 证据置信度 |")
    md.append("|---|---|---:|---|")
    for c in competitors:
        md.append(f"| {c['name']} | {c['category']} | {c['total']:.1f} | {c['confidence']} |")
    md += ["", "## 来源", ""]
    for i, (title, publisher, pubdate, url, support) in enumerate(sources, 1):
        md.append(f"{i}. [{title}]({url})，{publisher}，{pubdate}。支持：{support}。访问日期：{ACCESS_DATE}。")
    (WORK / "report-source.md").write_text("\n".join(md), encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    build_report()
