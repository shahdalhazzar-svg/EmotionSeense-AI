import csv, io, json, os
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Leading characters that spreadsheet applications interpret as formulas.
_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def _csv_safe(value) -> str:
    """Neutralize CSV formula injection without altering ordinary text."""
    text = str(value)
    stripped = text.lstrip(' \t\r\n')
    if text.startswith(('\t', '\r')) or stripped.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def csv_bytes(rows):
    out=io.StringIO(newline=''); w=csv.writer(out)
    w.writerow(['id','created_at','text','language','emotion','confidence','probabilities_json','model_version'])
    for a in rows:
        w.writerow([_csv_safe(v) for v in [
            a.id, a.created_at.isoformat(), a.text, a.language, a.emotion,
            a.confidence, json.dumps(a.probabilities, ensure_ascii=False), a.model_version,
        ]])
    return out.getvalue().encode('utf-8-sig')


def _has_arabic(value: str) -> bool:
    return any('\u0600' <= ch <= '\u06ff' for ch in value)


def _arabic_ready(value: str) -> str:
    if not _has_arabic(value):
        return value
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(value))
    except ImportError:
        # requirements-core.txt installs both libraries; keep a non-crashing fallback.
        return value


def _register_unicode_font():
    candidates=[]
    if os.name=='nt':
        candidates += [Path('C:/Windows/Fonts/arial.ttf'),Path('C:/Windows/Fonts/tahoma.ttf')]
    candidates += [Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),Path('/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf')]
    for font_path in candidates:
        if font_path.is_file():
            try:
                if 'EmotionSenseUnicode' not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont('EmotionSenseUnicode',str(font_path)))
                return 'EmotionSenseUnicode'
            except Exception:
                continue
    return 'Helvetica'


def pdf_bytes(rows, summary=None):
    out=io.BytesIO();doc=SimpleDocTemplate(out,pagesize=landscape(A4),rightMargin=24,leftMargin=24,topMargin=28,bottomMargin=28)
    font=_register_unicode_font();styles=getSampleStyleSheet()
    title=ParagraphStyle('EmotionTitle',parent=styles['Title'],fontName=font,fontSize=16,leading=22)
    subtitle=ParagraphStyle('EmotionSubtitle',parent=styles['Normal'],fontName=font,fontSize=9,leading=13,spaceAfter=8)
    cell=ParagraphStyle('EmotionCell',parent=styles['BodyText'],fontName=font,fontSize=7,leading=9,wordWrap='CJK')
    cell_rtl=ParagraphStyle('EmotionCellRTL',parent=cell,alignment=2)
    story=[Paragraph('EmotionSense AI — Analysis Report',title)]
    if summary:
        period=f"{summary.get('from') or 'all'} to {summary.get('to') or 'all'}"
        subtitle_text=(f"Records: {summary.get('total', len(rows))} · "
                       f"Average confidence: {summary.get('average_confidence', 0):.1%} · "
                       f"Period: {period}")
        story.append(Paragraph(escape(subtitle_text),subtitle))
    story.append(Spacer(1,8))
    headers=['ID','Date','Language','Emotion','Confidence','Text']
    data=[[Paragraph(escape(x),cell) for x in headers]]
    for a in rows:
        values=[str(a.id),a.created_at.strftime('%Y-%m-%d'),a.language,a.emotion,f'{a.confidence:.1%}',a.text[:240]]
        data.append([Paragraph(escape(_arabic_ready(v)),cell_rtl if _has_arabic(v) else cell) for v in values])
    table=Table(data,repeatRows=1,colWidths=[35,75,55,65,65,470])
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#A58BBE')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.3,colors.grey),('FONTSIZE',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F8F7F5')]),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5)]))
    story.append(table);doc.build(story);return out.getvalue()
