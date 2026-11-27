"""Final audit of the actual outputs, independent of the organizer's moves."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
BUILD = Path(__file__).resolve().parent
RECORDS = ROOT / '90_整理记录'
PACK = ROOT / '00_今晚汇报_20261016'
NS = {'p':'http://schemas.openxmlformats.org/presentationml/2006/main',
      'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
      'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    manifest = json.loads((RECORDS/'原始文件清单与移动映射.json').read_text(encoding='utf-8'))
    result = {'task_id':'MAT-20261016', 'audited_at':datetime.now(timezone(timedelta(hours=8))).isoformat()}
    checks = []
    def check(name: str, ok: bool, details=None) -> None:
        checks.append({'name':name,'passed':bool(ok),'details':details})

    original_results = []
    for item in manifest['files']:
        p=ROOT/item['organized_path']
        ok=p.is_file() and sha(p.read_bytes())==item['sha256'] and p.stat().st_size==item['bytes']
        original_results.append({'path':item['organized_path'],'sha256_and_bytes_match':ok,
                                 'modified_time_matches':p.stat().st_mtime_ns==item['modified_ns'] if p.exists() else False})
    check('all_9_original_materials_and_4_configs_preserved',all(i['sha256_and_bytes_match'] and i['modified_time_matches'] for i in original_results),original_results)
    backup=RECORDS/manifest['backup']
    with ZipFile(backup) as z:
        backup_items=[sha(z.read(i['original_path']))==i['sha256'] for i in manifest['files']]
        check('backup_contains_exact_original_13_files',len(z.namelist())==13 and all(backup_items) and z.testzip() is None,{'file_count':len(z.namelist()),'sha256':sha(backup.read_bytes())})
    check('backup_archive_sha256',sha(backup.read_bytes())==manifest['backup_sha256'])

    preserved=json.loads((BUILD/'preserved_workspace.json').read_text(encoding='utf-8'))
    check('existing_unrelated_workspace_files_unchanged',all((REPO/i['path']).is_file() and sha((REPO/i['path']).read_bytes())==i['sha256'] for i in preserved['files']),preserved['files'])
    outside_now=[]
    for line in subprocess.check_output(['git','status','--porcelain=v1','-z','-uall'],cwd=REPO).decode('utf-8').split('\0'):
        if line and not line[3:].startswith('聚类大创/'):
            outside_now.append((line[3:],line[:2]))
    outside_before=[(i['path'],i['status']) for i in preserved['files']]
    check('no_new_changes_outside_materials_folder',sorted(outside_now)==sorted(outside_before),{'existing_outside_changes':len(outside_before),'current_outside_changes':len(outside_now)})
    check('tracked_git_diff_unchanged',sha(subprocess.check_output(['git','diff','--binary'],cwd=REPO))==preserved['tracked_diff_sha256'])
    check('git_diff_check',subprocess.run(['git','diff','--check'],cwd=REPO,capture_output=True).returncode==0)

    generated=[ROOT/'00_先看这里_材料导航.md',*sorted(PACK.glob('*.md')),RECORDS/'整理说明与核验.md']
    link_results=[]
    broken=[]
    for p in generated:
        for raw in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
            url=raw.strip('<>').split(' "',1)[0]
            if url.startswith(('#','http:','https:','mailto:','app:','codex:')):
                continue
            dest=(p.parent/unquote(url.split('#',1)[0])).resolve()
            item={'file':p.relative_to(ROOT).as_posix(),'link':url,'exists':dest.exists()}
            link_results.append(item)
            if not dest.exists():broken.append(item)
    check('generated_markdown_relative_links',not broken,{'checked':len(link_results),'broken':broken})
    check('generated_document_metadata',all(all(k in p.read_text(encoding='utf-8') for k in ['版本：','状态：','2026-10-16','变更记录：']) for p in generated),{'documents':len(generated)})
    source_images=REPO/'docs/项目文档/规划与研究/assets/竞品分析报告'
    check('all_3_competitor_images_restored',all((ROOT/'02_调研竞品/assets/竞品分析报告'/f).read_bytes()==(source_images/f).read_bytes() for f in ['figure-001.png','figure-002.png','figure-003.png']))

    counts=[(74,145,'51.0%'),(73,145,'50.3%'),(67,145,'46.2%'),(91,145,'62.8%'),(77,113,'68.1%'),(87,145,'60.0%'),(56,145,'38.6%'),(77,145,'53.1%')]
    check('survey_displayed_ratios_recalculated',all(f'{n/d*100:.1f}%'==expected for n,d,expected in counts),{'ratios':len(counts),'raw_csv_recount':False})

    pptx=PACK/'01_聚类智学_项目汇报_5-8分钟_定稿.pptx'
    receipt=json.loads((BUILD/'pptx-validation-final.json').read_text(encoding='utf-8'))
    check('pptx_matches_validated_final_bytes',sha(pptx.read_bytes())==receipt['finalSha256'],{'sha256':sha(pptx.read_bytes())})
    check('pptx_structure_layout_fonts_chart_and_import',receipt['packageIntegrity']['status']=='pass' and receipt['presentationLayout']['finding_count']==0 and receipt['presentationLayout']['warning_count']==0 and receipt['nativeChartValidation']['passed'] and receipt['firstPartyImport']['passed'])
    with ZipFile(pptx) as z:
        slide_parts=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)])
        note_parts=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml',n)])
        notes_by_slide={int(re.search(r'(\d+)\.xml$',n).group(1)):'\n'.join(ET.fromstring(z.read(n)).itertext()) for n in note_parts}
        speech=(PACK/'02_逐页讲稿.md').read_text(encoding='utf-8')
        sections={int(n):s.strip() for n,s in re.findall(r'^## 第 (\d) 页[^\n]*\n([\s\S]*?)(?=^## |\Z)',speech,re.M)}
        check('pptx_8_slides_and_8_full_speaker_notes',len(slide_parts)==8 and len(note_parts)==8 and len(sections)==8 and all(s[:50] in notes_by_slide[n] for n,s in sections.items()),{'slides':len(slide_parts),'notes':len(note_parts),'spoken_chinese_characters':sum(len(re.findall(r'[\u4e00-\u9fff]',s)) for s in sections.values())})
        chart_xml=ET.fromstring(z.read('ppt/slides/charts/chart1.xml'))
        values=[float(v.text) for v in chart_xml.findall('.//c:val/c:numRef/c:numCache/c:pt/c:v',NS)]
        check('native_chart_values_match_report_rounded_ratios',values==[0.51,0.462,0.628],values)
        table_owners=[i for i in range(1,9) if ET.fromstring(z.read(f'ppt/slides/slide{i}.xml')).find('.//a:tbl',NS) is not None]
        check('three_native_editable_tables',table_owners==[3,4,7],table_owners)
    pngs=[BUILD/f'slides/slide-{n:02d}.png' for n in range(1,9)]
    check('all_8_final_slides_rendered',all(p.exists() and p.stat().st_size>5000 for p in pngs))
    result.update({'checks':checks,'passed':all(x['passed'] for x in checks),'check_count':len(checks),
                   'generated_markdown_link_count':len(link_results),
                   'manual_review':'Executor reviewed all 8 final slide renders; no clipping, overlap, missing labels or unresolved placeholders after revision. This is not independent teaching review or a native PowerPoint acceptance.',
                   'preserved_historical_link':'01_项目方案/聚类智学项目计划案.md retains one pre-existing obsolete ADR relative link; current ADR is linked from navigation and fact sheet.',
                   'limitations':['No native PowerPoint open/save verification','No product tests or current remote CI rerun','Raw survey CSV unavailable; report ratios only','No teacher approval, research efficacy or release acceptance inferred']})
    out=RECORDS/'最终核验结果_20261016.json'
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'checks':len(checks),'links':len(link_results),'failed':[i for i in checks if not i['passed']],'audit':str(out)},ensure_ascii=False))
    if not result['passed']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
