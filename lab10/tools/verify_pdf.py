"""Render all PDF pages locally for visual QA and record content checks."""
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
from pypdf import PdfReader

lab = Path(__file__).resolve().parents[1]
qa = lab / 'pdf-qa' / ('render-' + str((lab / 'report.pdf').stat().st_mtime_ns))
qa.mkdir(parents=True, exist_ok=True)
poppler = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe'
subprocess.run([str(poppler), '-r', '70', '-png', str(lab / 'report.pdf'), str(qa / 'page')], check=True)
pages = sorted(qa.glob('page-*.png'))
for offset in range(0, len(pages), 12):
    sheet = Image.new('RGB', (960, 4 * 455), '#dbe3de')
    draw = ImageDraw.Draw(sheet)
    for index, file in enumerate(pages[offset:offset+12]):
        image = Image.open(file).convert('RGB')
        image.thumbnail((302, 425))
        x, y = (index % 3) * 320 + (320 - image.width) // 2, (index // 3) * 455 + 22
        sheet.paste(image, (x, y))
        draw.text(((index % 3) * 320 + 12, (index // 3) * 455 + 5), file.stem, fill='#17342e')
    sheet.save(qa / f'contact-{offset//12+1:02}.png')
reader = PdfReader(lab / 'report.pdf')
text = '\n'.join(page.extract_text() or '' for page in reader.pages)
result = {'pages': len(reader.pages), 'renderedPages': len(pages), 'renderDirectory': str(qa), 'textCharacters': len(text),
          'replacementCharacters': text.count('\ufffd'), 'hasKazakhTitle': 'Web-қосымшаларды тестілеу' in text,
          'hasQuestions': 'Web Testing кезінде қандай ақаулар жиі кездеседі?' in text,
          'screenshotsDeclared': len(json.loads((lab/'results-summary.json').read_text(encoding='utf-8'))['screenshots'])}
(lab / 'pdf-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
assert result['pages'] == result['renderedPages'] and result['hasKazakhTitle'] and result['hasQuestions']
