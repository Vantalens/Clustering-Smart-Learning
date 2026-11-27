import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { Presentation, PresentationFile, FileBlob } from 'file:///C:/Users/Owen/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const BUILD = path.dirname(fileURLToPath(import.meta.url));
const workspaceDir = path.resolve(BUILD, '../../..');
const MATERIALS = path.join(workspaceDir, '聚类大创');
const PACK = path.join(MATERIALS, '00_今晚汇报_20261016');
const SKILL_DIR = 'C:/Users/Owen/.codex/plugins/cache/openai-primary-runtime/presentations/26.1013.11914/skills/presentations';
const RUNTIME_PYTHON = 'C:/Users/Owen/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe';
process.env.RUNTIME_NODE_MODULES = 'C:/Users/Owen/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
const { finalizePresentation, resolvePresentationFont, applyPresentationChartFont } = await import(pathToFileURL(path.join(SKILL_DIR, 'container_tools/artifact_tool_utils.mjs')).href);
const FONT = resolvePresentationFont({fontFamily:'Microsoft YaHei'});
const C = {ink:'#142D42', muted:'#4B6274', accent:'#1B6783', teal:'#197B70', paper:'#FAFBFC', white:'#FFFFFF', border:'#D3DFE7', amber:'#94632D'};
const p = Presentation.create({slideSize:{width:1280,height:720}});
const speech = await fs.readFile(path.join(PACK,'02_逐页讲稿.md'),'utf8');
const chunks = [...speech.matchAll(/^## 第 (\d) 页[^\n]*\n([\s\S]*?)(?=^## |$(?![\s\S]))/gm)];
const notes = new Map(chunks.map(x=>[Number(x[1]),x[2].trim()]));

function text(slide,value,x,y,w,h,size=28,color=C.ink,bold=false) {
  const s=slide.shapes.add({geometry:'textbox',name:value.slice(0,30),position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
  s.text=value;
  s.text.style={fontSize:size,typeface:FONT,color,bold,verticalAlignment:'top',lineSpacing:1.15,insets:0};
  s.text.insets=0;
  return s;
}
function slide(title,n,source='') {
  const s=p.slides.add();
  s.background.fill=C.paper;
  text(s,title,64,54,1152,78,44,C.ink,true);
  if(source) text(s,source,64,658,1088,40,17,C.muted);
  text(s,String(n).padStart(2,'0'),1170,658,46,30,17,C.muted);
  s.speakerNotes.text=(notes.get(n)||'')+'\n\n资料依据：'+source+'\n完整来源路径与版本边界见《05_当前事实与材料差异.md》。';
  return s;
}
function table(slide,values,widths,{x=64,y=176,w=1152,h=398,size=25}={}) {
  const t=slide.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width:w,height:h,columnWidths:widths,values});
  t.borders.assign({style:'solid',fill:C.border,width:1});
  for(let r=0;r<values.length;r++) {
    t.rows[r].height=r===0?58:(h-58)/(values.length-1);
    for(let c=0;c<values[0].length;c++) {
      const cell=t.getCell(r,c);
      cell.fill=r===0?C.ink:(r%2?C.white:'#F0F5F8');
      cell.text.style={fontSize:size,typeface:FONT,bold:r===0,color:r===0?C.white:C.ink,verticalAlignment:'middle'};
    }
  }
  return t;
}
async function addImage(slide,source,position) {
  const bytes=await fs.readFile(source);
  slide.images.add({blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),contentType:'image/png',alt:'项目已有 K-Means 内存演示界面截图，源于 2026-10-10 制作材料',fit:'contain',position});
}

// 1. Minimal cover.
{
 const s=p.slides.add();s.background.fill=C.ink;
 text(s,'聚类智学',64,132,1152,116,76,C.white,true);
 text(s,'认知驱动的聚类算法智能教学\n与可视化实验平台的设计与实现',68,282,1120,138,39,C.white);
 text(s,'项目进展汇报',68,494,660,52,29,'#9ED7DB',true);
 text(s,'2026 年 10 月 16 日',68,560,1000,38,24,'#D2DFE7');
 s.speakerNotes.text=notes.get(1)+'\n\n项目题名依据：聚类智学项目策划案_优化稿.md 及当前 PRD。';
}
// 2. Editable quantitative evidence.
{
 const s=slide('问卷反映的学习需求',2,'来源：调研 PDF 第 1、3、4、10、11 页。图中为多选题，试用意愿为单选题。');
 const ch=s.charts.add('bar',{
  position:{left:64,top:188,width:836,height:375},
  categories:['概念理解困难','知识迁移困难','可靠性改进诉求'],
  series:[{name:'占有效样本比例',values:[0.510,0.462,0.628],fill:C.accent}],
  barOptions:{direction:'column',grouping:'clustered',gapWidth:100},hasLegend:false,
  xAxis:{textStyle:{fontSize:23,typeface:FONT,fill:C.ink},line:{fill:C.border,width:1},majorGridlines:null},
  yAxis:{min:0,max:0.8,majorUnit:0.2,numberFormatCode:'0%',textStyle:{fontSize:20,typeface:FONT,fill:C.muted},majorGridlines:{fill:C.border,width:1}},
  dataLabels:{showValue:true,position:'outEnd',numberFormatCode:'0.0%',numberFormatSourceLinked:false,textStyle:{fontSize:25,typeface:FONT,fill:C.ink,bold:true}},
  chartFill:'none',plotAreaFill:'none',chartLine:{fill:'none',width:0},plotAreaLine:{fill:'none',width:0}
 });
 applyPresentationChartFont(ch,{fontFamily:FONT});
 text(s,'145 份',958,184,280,68,45,C.accent,true);
 text(s,'有效问卷\n原始记录 152 份',960,266,254,82,25,C.muted);
 text(s,'56 人',958,386,260,68,45,C.teal,true);
 text(s,'明确愿意试用\n占有效样本 38.6%',960,468,254,86,25,C.muted);
 text(s,'问卷提供需求线索，平台学习效果仍需通过实际试用验证',64,590,1152,44,26,C.ink,true);
 s.speakerNotes.text+='\n补充口径：Q8 概念困难 74/145、迁移困难 67/145；Q5 可靠性改进诉求 91/145。Q5 全样本比例不等于 AI 实际故障发生率。原始 CSV 未在本文件夹提供，本次未重算原始问卷。';
}
// 3. Flat typographic learning sequence.
{
 const s=slide('学生的学习活动与平台方案',3,'依据：当前 PRD、策划优化稿和工程交付记录。各算法按课程语义分层展示。');
 table(s,[['学习活动','学生与系统做什么'],['1. 先做预测','学生表达判断与理由，明确需要检验的问题'],['2. 操作实验','编辑数据或参数，观察算法过程与历史帧'],['3. 依据事实解释','Tutor 引用实验状态，动作经过权限与版本检查'],['4. 撤去辅助再检查','用新的案例，检查概念解释与方法选择']],[340,812],{y:160,h:350,size:26});
 text(s,'完整逐步：K-Means、DBSCAN、凝聚式层次聚类',64,542,1152,44,27,C.ink,true);
 text(s,'关键阶段：GMM、谱聚类、模糊 C-Means',64,590,1152,44,27,C.ink,true);
}
// 4. Native status table with scoped completion.
{
 const s=slide('当前工程进展与验收边界',4,'依据：本地 main 313967f、PR #34 工程与审核记录。本次未重新执行产品测试。');
 table(s,[['工作范围','已有工程基础','后续验收重点'],['实验与记录','六算法工作台、账号持久化、历史回放','当前演示环境与异常路径复查'],['辅导与测评','当前帧 Tutor Stub、挑战与无辅助测评','教师内容审核、解释评分与学习者试用'],['运行与交付','预算、审计、内容版本与候选演练工具','真实模型验证、独立复现和正式候选']],[215,490,447],{h:363,size:24});
 text(s,'默认使用 Stub 与合成数据',64,576,1152,48,32,C.teal,true);
 s.speakerNotes.text+='\n当前本地 HEAD：313967f74c607af5d2141a3f96b71967dd6256a5。该提交题名含 PR #34，较旧 progress/README/阶段记录保留历史状态。测试与签署以各记录绑定的版本为准。';
}
// 5. Sourced screenshot, kept distinct from a live acceptance record.
{
 const s=slide('案例：初始化、收敛与全局最优',5,'图：2026-10-10 已有 K-Means 内存演示截图。用于说明工作台，现场结果需实际运行。');
 text(s,'固定数据、K 与预处理\n只改变初始化',64,170,650,94,35,C.ink,true);
 text(s,'先预测两次结果是否相同',64,299,650,52,29,C.accent,true);
 text(s,'比较中心、划分与实际 SSE\n由程序复算支持实验结论',64,365,650,96,29,C.muted);
 text(s,'换一个未做过的案例\n检查解释与迁移表现',64,498,650,92,29,C.muted);
 const img=path.join(workspaceDir,'clustering_outputs/参赛材料_20261010/制作与核验/assets/kmeans.png');
 await addImage(s,img,{left:775,top:154,width:441,height:466});
 s.speakerNotes.text+='\n图片原始路径：clustering_outputs/参赛材料_20261010/制作与核验/assets/kmeans.png。图中 SSE 是截图所在运行值，不是两次对照实验的研究结果。不得把两次 SSE 相同当作全局最优证明。';
}
// 6. Mechanism and research plan, no unverified superiority claims.
{
 const s=slide('研究特色与验证方法',6,'依据：研究方案、课程矩阵、PRD 与审核交接。8–12 人为拟议预测试目标。');
 text(s,'聚类实验中的可核验教学机制',64,168,1152,54,34,C.accent,true);
 text(s,'预测、解释与语义操作提供学习证据\n程序核验实验事实，权限规则约束教学动作\n干预后检查理解，再用未见案例评价迁移',64,247,1152,144,29,C.ink);
 text(s,'下一步验证安排',64,438,1152,54,34,C.teal,true);
 text(s,'先审核案例与评分量表，再安排 8–12 人可用性预测试\n正式比较前冻结条件、样本和评分规则\n教学效果与因果结论依据实际研究数据判断',64,510,1152,130,28,C.muted);
}
// 7. Native table for concrete owners and reviewable outputs.
{
 const s=slide('下一阶段五人分工建议',7,'依据：五人分工方案。以下为下一阶段建议，负责人、日期与成果归属需在会上确认。');
 table(s,[['成员','下一阶段主责','可检查产物'],['尧望','固定演示版本、集成与验收','版本清单与验收安排'],['胡育诚','实验工作台与恢复路径复查','交互复查记录与缺陷'],['刘可欣','首批教学案例与算法事实复核','案例卡与复算记录'],['李子正','当前帧 Tutor、降级与模型启用条件','联调记录与条件清单'],['卢欣悦','测试脚本、试用资料与会议纪要','试用包与问题台账']],[175,565,412],{y:166,h:436,size:25});
}
// 8. Concrete decisions for the discussion.
{
 const s=slide('今晚请老师确认的事项',8,'会后记录每项决定的负责人、约定日期和验收产物。申报字段按学校正式通知核实。');
 const rows=[['首批知识点','是否优先以 K-Means 初始化与收敛为试用案例'],['内容与量规','由谁审核误概念、对照案例和解释评分规则'],['试用与授权','在哪门课程、何时试用，需要哪些授权与审批'],['下次阶段检查','何时检查，需提交哪些演示、缺陷和研究证据']];
 rows.forEach((r,i)=>{
  const y=178+i*105;
  text(s,r[0],64,y,284,58,33,i%2?C.teal:C.accent,true);
  text(s,r[1],364,y+3,850,75,29,C.ink);
 });
}

await fs.mkdir(PACK,{recursive:true});
const candidatePath=path.join(BUILD,'briefing-draft.pptx');
await (await PresentationFile.exportPptx(p)).save(candidatePath);
const finalPath=path.join(PACK,'01_聚类智学_项目汇报_5-8分钟_定稿.pptx');
const result=await finalizePresentation({
 workspaceDir,candidatePath,finalPath,pythonExecutable:RUNTIME_PYTHON,
 integrityValidatorPath:path.join(SKILL_DIR,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(SKILL_DIR,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--validate-heading-fit','--require-native-table-slide','3','--require-native-table-slide','4','--require-native-table-slide','7'],
 explicitTotalSlideCount:8,requiredNativeTableOwnerSlides:[3,4,7],requiredNativeChartOwnerSlides:[2],materializeLiteralChartWorkbooks:true,
 fontPolicy:{basis:'design',families:[FONT]},verifyArtifactToolImport:true,
 receiptPath:path.join(BUILD,'pptx-validation-final.json')
});
console.log(JSON.stringify({phase:'finalized',finalPath,result}));
const finalDeck=await PresentationFile.importPptx(await FileBlob.load(finalPath));
const previewDir=path.join(BUILD,'slides');await fs.mkdir(previewDir,{recursive:true});
for(const [i,s] of finalDeck.slides.items.entries()) {
 const preview=await finalDeck.export({slide:s,format:'png',scale:1});
 const output=path.join(previewDir,`slide-${String(i+1).padStart(2,'0')}.png`);
 await fs.writeFile(output,new Uint8Array(await preview.arrayBuffer()));
 console.log(JSON.stringify({phase:'rendered',slide:i+1,path:output}));
}
await fs.writeFile(path.join(BUILD,'deck-inspect.ndjson'),(await finalDeck.inspect({kind:'slide,textbox,chart,table,notes',maxChars:100000})).ndjson);
