from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUT = Path(__file__).parent / "聚类智学项目计划案_百度千帆版.docx"
NAVY = "17365D"
PALE = "EEF4F8"
GRID = "D9D9D9"


def set_cell_fill(cell, color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_margins(cell, top=105, start=120, bottom=105, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_borders(cell, color=GRID):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "6")
        node.set(qn("w:color"), color)


def font(run, size=11, bold=False, color="000000", name="Microsoft YaHei"):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("第 ")
    font(run, 9, color="666666")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    paragraph._p.append(fld)
    run = paragraph.add_run(" 页")
    font(run, 9, color="666666")


def body(doc, text, bold_lead=None):
    p = doc.add_paragraph(style="Body Text")
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        font(r, 11, True)
        r = p.add_run(text[len(bold_lead):])
        font(r, 11)
    else:
        font(p.add_run(text), 11)
    return p


def bullet(doc, text, level=0):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    font(p.add_run(text), 10.8)
    return p


def heading(doc, text, level=1):
    p = doc.add_paragraph(text, style=f"Heading {level}")
    return p


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    hdr = table.rows[0]
    for i, value in enumerate(headers):
        cell = hdr.cells[i]
        cell.width = Inches(widths[i])
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_fill(cell, NAVY)
        set_cell_margins(cell)
        set_cell_borders(cell)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        font(p.add_run(value), 9.5, True, "FFFFFF")
    for r_idx, row in enumerate(rows):
        added_row = table.add_row()
        tr_pr = added_row._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:cantSplit"))
        cells = added_row.cells
        for i, value in enumerate(row):
            cells[i].width = Inches(widths[i])
            cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cells[i])
            set_cell_borders(cells[i])
            if r_idx % 2:
                set_cell_fill(cells[i], PALE)
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 0 else WD_ALIGN_PARAGRAPH.LEFT
            font(p.add_run(value), 9.3)
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    return table


doc = Document()
section = doc.sections[0]
section.page_width = Inches(8.5)
section.page_height = Inches(11)
section.top_margin = Inches(0.72)
section.bottom_margin = Inches(0.68)
section.left_margin = Inches(0.78)
section.right_margin = Inches(0.78)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Microsoft YaHei"
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
normal.font.size = Pt(11)
normal.paragraph_format.line_spacing = 1.35
normal.paragraph_format.space_after = Pt(6)

for style_name, size, before, after in (("Heading 1", 17, 15, 8), ("Heading 2", 13, 10, 5)):
    st = styles[style_name]
    st.font.name = "Microsoft YaHei"
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = RGBColor(0, 0, 0)
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.keep_with_next = True

styles["Title"].font.name = "Microsoft YaHei"
styles["Title"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
styles["Title"].font.color.rgb = RGBColor(0, 0, 0)

for sec in doc.sections:
    add_page_number(sec.footer.paragraphs[0])

# Cover
doc.add_paragraph("\n\n\n")
p = doc.add_paragraph(style="Title")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(p.add_run("聚类智学——认知驱动的聚类算法智能教学与可视化实验平台计划案"), 25, True)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(p.add_run("面向高校算法课程的状态感知学习平台"), 13, color="404040")
doc.add_paragraph("\n\n")
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(p.add_run("第一阶段范围  完整聚类建模与多算法比较"), 11, True, NAVY)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(p.add_run("模型方案  百度千帆大模型服务  教育专用智能体外层"), 11, True, NAVY)
doc.add_paragraph("\n\n\n")
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(p.add_run("项目方向与功能定稿版"), 11, color="555555")
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(p.add_run("2026 年 9 月"), 10.5, color="777777")

doc.add_page_break()
heading(doc, "一 项目方向", 1)
body(doc, "本项目面向高校计算机、人工智能和数据科学课程，建设以知识理解、吸收、掌握和迁移为目标的状态感知教学平台。第一阶段围绕完整聚类建模流程分层覆盖六类算法：K-Means、DBSCAN 和凝聚式层次聚类提供完整逐步教学，高斯混合模型（GMM）、谱聚类和模糊 C-Means 提供关键阶段教学。可视化用于解释算法假设、承载预测与交互、比较不同聚类结构并暴露认知问题，不把单纯算法动画或实验操作作为项目目标。")
heading(doc, "1 核心学习闭环", 2)
body(doc, "学习前诊断 → 动态讲解 → 预测与交互 → 启发式答疑 → 针对性反馈 → 练习巩固 → 迁移评价 → 延迟复习")
heading(doc, "2 总体架构", 2)
body(doc, "平台采用“百度千帆大模型服务 + 教育专用智能体外层 + 可视化教学组件”的三层结构。百度千帆暂作为通用大模型底座，负责语言理解和内容生成；教育专用智能体外层负责学生状态、教学目标、启发式答疑、教学策略、工具调用和掌握评价；确定性程序负责六种核心聚类算法的计算、评价与可视化执行。")
body(doc, "模型接入原则：第一阶段暂定百度千帆，不使用 OpenAI。模型调用封装为可替换适配层，避免教学逻辑与单一模型绑定；课程知识、教学规则、学生状态和决策日志保留在平台侧。", "模型接入原则：")
heading(doc, "3 第一阶段边界", 2)
bullet(doc, "首期分层建设六类聚类算法：K-Means、DBSCAN 和凝聚式层次聚类提供完整逐步教学；GMM、谱聚类和模糊 C-Means 提供关键阶段教学。课程同时覆盖数据表示与预处理、距离与相似性、评价指标、稳定性、失败模式和算法选型；MiniBatch K-Means、OPTICS、HDBSCAN、Mean Shift、BIRCH 与 Affinity Propagation 只作为教程与比较学习内容，不承诺首期等深交互实现。")
bullet(doc, "不建设全学科平台、多智能体协作、摄像头情绪识别、课程市场和复杂教务系统。")
bullet(doc, "算法结果由确定性程序计算，大模型只在教育专用外层约束下参与答疑与教学决策。")
bullet(doc, "目标是证明学习闭环有效，而不是堆叠聊天、动画、题库等孤立功能。")

doc.add_page_break()
heading(doc, "二 核心功能", 1)
add_table(doc, ["模块", "主要功能", "第一阶段产出"], [
    ("知识地图", "组织数据表示、距离与相似性、中心与密度、层次与图结构、硬分配与软分配、评价指标、稳定性、失败模式和算法选型。", "六种核心算法的知识点、算法族关系及先修图谱"),
    ("学习前诊断", "检查先修知识、已有理解和典型误区，建立初始知识状态。", "诊断题与初始 LearnerState"),
    ("多表征教学", "用文字、公式、动画、数据表、代码、正例和反例解释同一概念。", "至少五类教学组件"),
    ("状态感知", "采集答题、预测、自然语言解释、可视化操作、提示使用和迁移表现。", "LearningEvidence 证据记录"),
    ("启发式答疑", "接受学生主动提问，通过追问、提示、类比、反例和分步支架引导思考。", "问题定位 回答 理解检查"),
    ("智能教学编排", "依据知识状态选择讲解、追问、回补先修知识、切换表征、练习或复习。", "结构化 TeachingDecision"),
    ("掌握度评价", "分别评价识记、理解、应用、分析和迁移，避免凭单题或完成进度判断掌握。", "MasteryRecord 与复习安排"),
    ("教师端", "展示知识状态、学生提问、误区、学习轨迹、智能体干预及前后表现变化。", "班级概览与可审计日志"),
], [1.05, 3.35, 2.25])
heading(doc, "核心数据对象", 2)
body(doc, "LearnerState 记录知识点掌握度、误区、信心和提示依赖；LearningEvidence 记录回答、解释、预测、操作和迁移结果；StudentQuestion 记录问题、知识点和学习位置；TeachingContext 汇总目标、资料、状态与可用组件；TeachingDecision 输出诊断、策略和工具调用；TeachingAction 表示具体教学动作；MasteryRecord 记录干预前后表现与后续安排。")

heading(doc, "三 教育专用智能体外层", 1)
body(doc, "教育专用智能体外层不重新训练基础模型，而是在百度千帆之外增加可控的教学运行机制。它把学生问题、知识状态、当前目标和课程资料组织成模型上下文，并对模型输出进行结构化校验、工具白名单检查和教学策略约束。")
heading(doc, "1 主要组成", 2)
bullet(doc, "学生知识状态管理，以及教学目标与先修关系。")
bullet(doc, "学生问题理解、知识点定位，以及不同聚类算法家族的典型误区和失败模式规则。")
bullet(doc, "苏格拉底提问、逐级提示、类比、反例和分步支架策略。")
bullet(doc, "审核后的课程资料检索、内容约束和教学工具白名单。")
bullet(doc, "结构化输出校验、掌握度更新、复习安排和教师复核日志。")
heading(doc, "2 输入与输出", 2)
add_table(doc, ["输入", "结构化输出"], [
    ("学生当前问题与所在学习位置", "问题意图与关联知识点"),
    ("当前教学目标与学生知识状态", "诊断结果与置信度"),
    ("最近学习证据与课程知识库", "启发式答疑策略及对学生的回答或追问"),
    ("当前可调用的教学组件", "教学动作与下一步理解检查"),
], [3.1, 3.55])
heading(doc, "3 启发式答疑规则", 2)
body(doc, "智能体先判断学生卡在哪个知识点及问题原因，默认通过追问让学生表达已有理解；随后根据状态提供逐级提示、类比、局部示例或可视化操作。若学生连续无法推进，则提高提示强度并最终给出完整解释，避免无效反问。每轮答疑后必须安排预测、解释或应用任务，把新证据写回知识状态，再决定继续、回补或进入下一知识点。回答必须依据审核后的课程知识库；证据不足时应明确说明。")

heading(doc, "四 创新方向与验证方式", 1)
heading(doc, "1 主要创新", 2)
bullet(doc, "多证据知识诊断：不仅看题目对错，还根据解释、预测和可视化交互判断学生如何理解。")
bullet(doc, "状态感知的启发式答疑：结合学生所处学习环节和知识状态回答，而不是脱离课程上下文进行通用问答。")
bullet(doc, "教育专用智能体外层：在百度千帆外建立学生模型、教学策略、答疑规则、工具约束和评价机制。")
bullet(doc, "多表征动态编排：依据困难类型切换公式、几何直觉、动画、代码、正例和反例。")
bullet(doc, "知识状态驱动教学：形成“状态判断—策略选择—教学动作—新证据—状态更新”的连续闭环。")
bullet(doc, "掌握与迁移验证：使用新数据、新问题和算法对比判断学生能否迁移知识。")
bullet(doc, "教师可审计：保留学生问题、诊断证据、策略理由、模型回答、工具调用和干预结果。")
heading(doc, "2 统一创新表述", 2)
body(doc, "平台以百度千帆作为通用大模型底座，在其外构建教育专用智能体层，利用学生答题、提问、解释和可视化交互证据持续更新知识状态，为学生提供启发式答疑并动态编排多表征教学活动，通过迁移任务验证知识掌握。")
heading(doc, "3 对比验证", 2)
add_table(doc, ["条件", "教学能力", "验证重点"], [
    ("固定教学流程", "所有学生采用相同步骤和反馈", "作为基础对照"),
    ("普通通用模型", "能对话答疑，但不稳定感知学习状态和调用教学组件", "验证单纯聊天能力的局限"),
    ("教育专用智能体", "持续使用学习证据，执行教学策略并完成理解检查和状态更新", "验证学习闭环与迁移效果"),
], [1.35, 3.35, 1.95])

heading(doc, "五 建设阶段与验收", 1)
heading(doc, "1 建设阶段", 2)
add_table(doc, ["阶段", "工作内容", "阶段结果"], [
    ("一", "完成六种核心算法的知识地图、每个算法家族的代表性误区、教学目标和掌握标准。", "课程与评价基线"),
    ("二", "完成文字、公式、动画、代码、交互和练习组件。", "多表征教学资源"),
    ("三", "完成学习证据、学生问题采集和知识状态更新。", "可持续更新的学生模型"),
    ("四", "接入百度千帆，完成教育专用智能体外层、启发式答疑和结构化决策接口。", "受约束的教学智能体"),
    ("五", "贯通诊断、提问、答疑、学习活动、评价、复习和教师查看。", "端到端演示闭环"),
    ("六", "比较三种教学条件，形成测试记录、研究报告和答辩材料。", "效果证据与项目成果"),
], [0.65, 4.25, 1.75])
heading(doc, "2 最低验收标准", 2)
bullet(doc, "完整覆盖 K-Means、凝聚式层次聚类、DBSCAN、GMM、谱聚类和模糊 C-Means 六种核心算法，并为中心、层次、密度、概率、图和模糊聚类六类机制各提供至少 2 个带证据的典型误区或失败模式。")
bullet(doc, "提供文字、公式、动画、交互和练习五类教学组件；同一知识点可按状态选择至少 3 种教学路径。")
bullet(doc, "智能体可接受课程内提问，并采用追问、分步提示、类比或反例进行启发式回答。")
bullet(doc, "每次答疑后必须进行理解检查并更新知识状态；每次决策包含问题定位、诊断依据、策略、动作和评价问题。")
bullet(doc, "完成不少于 30 条带标签的学习过程与学生提问测试样例。")
bullet(doc, "完整展示“学生提问—启发式答疑—学习活动—迁移检查—状态更新”闭环。")
bullet(doc, "答辩用两个不同知识状态的学生案例，展示不同诊断、教学路径和后续迁移验证，不把模型聊天或动画运行本身作为创新证明。")

doc.core_properties.title = "聚类智学——认知驱动的聚类算法智能教学与可视化实验平台计划案"
doc.core_properties.subject = "大创项目方向 功能 智能体架构 创新与验收"
doc.core_properties.author = "项目组"
doc.save(OUT)
print(OUT)
