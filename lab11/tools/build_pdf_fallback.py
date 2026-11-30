"""Render the exact report content model to a standalone PDF if Word cannot run.

This is deliberately not described as a Word conversion. The PDF preserves the
text, tables, image captions and figures from report-content.json and is checked
with Poppler. Word's pagination remains a separate unverified limitation.
"""
from pathlib import Path
import html
import json

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, KeepTogether, LongTable, PageBreak, Paragraph, SimpleDocTemplate,
    Spacer, TableStyle,
)

LAB=Path(__file__).resolve().parents[1]
pdfmetrics.registerFont(TTFont('ArialKZ',r'C:\Windows\Fonts\arial.ttf'))
pdfmetrics.registerFont(TTFont('ArialKZBold',r'C:\Windows\Fonts\arialbd.ttf'))
pdfmetrics.registerFontFamily('ArialKZ',normal='ArialKZ',bold='ArialKZBold')
styles={
    'p':ParagraphStyle('BodyKZ',fontName='ArialKZ',fontSize=10.8,leading=14,spaceAfter=7,textColor=colors.black),
    'title':ParagraphStyle('TitleKZ',fontName='ArialKZBold',fontSize=25,leading=31,spaceAfter=20,alignment=TA_CENTER),
    'subtitle':ParagraphStyle('SubTitleKZ',fontName='ArialKZ',fontSize=14,leading=20,spaceAfter=20,alignment=TA_CENTER),
    'h1':ParagraphStyle('HeadingKZ1',fontName='ArialKZBold',fontSize=15,leading=19,spaceBefore=17,spaceAfter=9,keepWithNext=True),
    'h2':ParagraphStyle('HeadingKZ2',fontName='ArialKZBold',fontSize=12,leading=16,spaceBefore=12,spaceAfter=7,keepWithNext=True),
    'caption':ParagraphStyle('CaptionKZ',fontName='ArialKZBold',fontSize=9.5,leading=12,spaceBefore=6,spaceAfter=9,keepWithNext=False),
    'cell':ParagraphStyle('CellKZ',fontName='ArialKZ',fontSize=8.5,leading=11,spaceAfter=0,splitLongWords=True),
    'head':ParagraphStyle('HeadKZ',fontName='ArialKZBold',fontSize=8.5,leading=11,spaceAfter=0,splitLongWords=True),
}


def para(text,style='p'):
    return Paragraph(html.escape(str(text)).replace('\n','<br/>'),styles[style])


blocks=json.loads((LAB/'report-content.json').read_text(encoding='utf-8'))
story=[Spacer(1,.75*inch),para('ПРАКТИКАЛЫҚ ЖҰМЫС 11','subtitle'),
       Spacer(1,.4*inch),para('ShopKZ өнімділігін және жүктемесін сынау','title'),
       para('Performance және Load Testing','subtitle'),Spacer(1,.5*inch)]
for text in ('Орындаушы __________________________________','Тобы _______________________________________','Оқытушы ____________________________________'):
    story.extend([para(text),Spacer(1,.25*inch)])
story.extend([Spacer(1,.75*inch),para('2026','subtitle'),PageBreak()])
for block in blocks:
    kind=block['type']
    if kind=='heading':story.append(para(block['text'],'h'+str(block['level'])))
    elif kind=='p':story.append(para(block['text']))
    elif kind=='code':story.append(para(block['text']))
    elif kind=='table':
        cap=para(block['caption'],'caption');cap.keepWithNext=True
        story.append(cap)
        rows=[[para(c,'head') for c in block['headers']]]
        rows.extend([[para(c,'cell') for c in row] for row in block['rows']])
        widths=block.get('widths')
        if widths:widths=[v/sum(widths)*504 for v in widths]
        table=LongTable(rows,colWidths=widths,repeatRows=1,hAlign='LEFT')
        table.setStyle(TableStyle([
            ('GRID',(0,0),(-1,-1),.4,colors.HexColor('#D9D9D9')),
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E7E7E7')),
            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
            ('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),
            ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
        ]))
        story.extend([table,Spacer(1,10)])
    elif kind=='figure':
        if block.get('screenshot'):story.append(PageBreak())
        path=LAB/block['path'];source=PILImage.open(path)
        w=504;h=w*source.height/source.width
        if h>520:h=520;w=h*source.width/source.height
        image=Image(str(path),width=w,height=h)
        story.append(KeepTogether([image,para(block['caption'],'caption')]))
        if block.get('text'):story.append(para(block['text']))


def page_number(canvas,doc):
    canvas.saveState();canvas.setFont('ArialKZ',9);canvas.drawCentredString(306,28,str(doc.page));canvas.restoreState()


output=LAB/'ShopKZ_Lab11_Report_KZ.pdf'
document=SimpleDocTemplate(str(output),pagesize=letter,leftMargin=54,rightMargin=54,topMargin=46,bottomMargin=46,
                          title='ShopKZ өнімділігін және жүктемесін сынау',author='')
document.build(story,onFirstPage=page_number,onLaterPages=page_number)
(LAB/'pdf-generation.json').write_text(json.dumps({'method':'ReportLab PDF from exact shared report-content.json',
                                                  'word_conversion':False,'bytes':output.stat().st_size},indent=2),encoding='utf-8')
print(str(output))
