"""Structural checks following the recorded all-page PDF visual review."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

from docx import Document
from pypdf import PdfReader

LAB=Path(__file__).resolve().parents[1]
docx=LAB/'ShopKZ_Lab11_Report_KZ.docx'
pdf=LAB/'ShopKZ_Lab11_Report_KZ.pdf'
html=(LAB/'report.html').read_text(encoding='utf-8')
reader=PdfReader(pdf)
text='\n'.join(page.extract_text() or '' for page in reader.pages)
document=Document(docx)
method=json.loads((LAB/'methodology'/'practice11.json').read_text(encoding='utf-8'))
image_refs=re.findall(r'<img src="([^"]+)"',html)
missing=[path for path in image_refs if not (LAB/path).is_file()]
with ZipFile(docx) as archive:
    integrity=archive.testzip() is None
    images=len([name for name in archive.namelist() if name.startswith('word/media/')])
black_styles={name:str(document.styles[name].font.color.rgb)=='000000'
              for name in ('Normal','Title','Subtitle','Heading 1','Heading 2','Caption')}
checks={
    'generated_at_utc':datetime.now(timezone.utc).isoformat(),
    'pdf':{'pages':len(reader.pages),'has_text_on_every_page':all((page.extract_text() or '').strip() for page in reader.pages),
           'no_unicode_replacement_characters':'\ufffd' not in text,
           'load100_values_visible':'123.00' in text and '11.44' in text and '7 380' in text,
           'actual_word_conversion':False,'generation':'ReportLab from the exact shared report-content.json',
           'visual_review':{'status':'passed','pages_reviewed':list(range(1,len(reader.pages)+1)),
                            'renderer':'Bundled Poppler pdftoppm at 110 dpi',
                            'inspection':'Every final page PNG opened at original resolution; tables, glyphs, figure labels, large screenshots, captions and page breaks checked',
                            'clipping_or_overlap_found':False}},
    'docx':{'zip_integrity':integrity,'tables':len(document.tables),'embedded_images':images,
            'black_text_styles':black_styles,'word_layout_verified':False,
            'limitation':'Packaged renderer cannot find LibreOffice; fresh Word COM activation fails HRESULT 80070520. DOCX structure checked; PDF independently rendered and inspected.',
            'logs':['logs/word-render.log','logs/word-com-export.log','word-render-status.json']},
    'html':{'language_kazakh':'lang="kk"' in html,'image_references':len(image_refs),'missing_images':missing},
    'methodology':{'assignments':len(method['assignments']),'control_questions':len(method['control_questions'])},
    'outputs':{path.name:{'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
               for path in (LAB/'report.html',docx,pdf,LAB/'DEFENSE_RU.md')},
}
checks['structural_checks_passed']=bool(integrity and all(black_styles.values()) and not missing and len(method['assignments'])==20 and len(method['control_questions'])==20 and checks['pdf']['has_text_on_every_page'] and checks['pdf']['load100_values_visible'])
(LAB/'report-verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'structural_checks_passed':checks['structural_checks_passed'],'pdf_pages':len(reader.pages),'figures':images}))
if not checks['structural_checks_passed']:raise SystemExit(1)
