# -*- coding: utf-8 -*-
"""PI 발표 v3 (컴팩트판). 회사 기획서 템플릿 기반, 본문 12장 + 부록 4장.

실행:  python -X utf8 build.py
결과:  ../ACT 기반 웨어하우스 관리 시스템_v2.pptx  (전체 16장)
       ../ACT 기반 웨어하우스 관리 시스템_요약.pptx (부록 뺀 12장)
이전 28장 버전: ../_백업_2026-12-02_v2/
"""
import copy, datetime as _dt, json, os, re
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.oxml.ns import qn
from textfix import clean_deck

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
TPL = os.path.join(ROOT, '..', '01_기획', 'PhysicalAI_프로젝트_기획서_템플릿.pptx')
ASSET = os.path.join(ROOT, '_assets_v2')
SRC = os.path.join(ASSET, 'src')
OUT = os.path.join(ROOT, 'ACT 기반 웨어하우스 관리 시스템_v2.pptx')
SUM_OUT = os.path.join(ROOT, 'ACT 기반 웨어하우스 관리 시스템_요약.pptx')
NOTES = json.load(open(os.path.join(ASSET, 'notes_v2.json'), encoding='utf-8'))

FONT = '맑은 고딕'
BLUE, RED = '0000FF', 'FF0000'           # 포인트 색: 진한 파랑, 빨강은 핵심 한 곳만
BODY, SUB, MUTE = '1F2937', '374151', '4B5563'
BP = ['B45309', '0E7490', '15803D', '1D4ED8', 'B91C1C']   # 노랑, 청록, 초록, 하늘, 빨강 (번호/단계 구분)
GRN_T, ORG_T, RED_T = '1E7A3C', 'C2410C', 'D7342B'        # 글자색: 완료/좋음, 주의, 문제
PANEL, HEADF, LINE, TINT = 'F3F5F9', 'E9EDF4', 'D5DBE5', 'EEF2FF'
X0, XR, W = 0.55, 19.45, 18.9            # 좌우 여백 0.55"
Y0, YB = 1.78, 10.5                      # 본문 영역

prs = Presentation(TPL)
LAYOUT = prs.slides[1].slide_layout
page_no = [1]
C, L, R_ = PP_ALIGN.CENTER, PP_ALIGN.LEFT, PP_ALIGN.RIGHT
MID = MSO_ANCHOR.MIDDLE


# ---------------------------------------------------------------- 기본 도구
def rgb(h): return RGBColor.from_string(h)


def style_run(run, size, bold=False, color=BODY, italic=False):
    if 12 <= size < 17: size += 1          # 본문, 표, 칩 한 단계 키움 (제목, 큰 숫자, 바닥글 제외)
    f = run.font
    f.size = Pt(size); f.bold = bold; f.italic = italic; f.name = FONT
    f.color.rgb = rgb(color)
    rPr = run._r.get_or_add_rPr()
    for tag in ('a:ea', 'a:cs'):
        el = rPr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rPr, qn(tag))
        el.set('typeface', FONT)


def add_runs(par, t, size, bold, color, italic=False):
    """'**굵게**', '!!파랑 굵게!!', '^^빨강 굵게^^'"""
    for tok in re.split(r'(\*\*.+?\*\*|!!.+?!!|\^\^.+?\^\^|\{\{[0-9A-F]{6}:.+?\}\})', t):
        if not tok:
            continue
        if tok.startswith('{{'):
            style_run(par.add_run(), size, True, tok[2:8], italic); par.runs[-1].text = tok[9:-2]
            continue
        if tok.startswith('**'):
            style_run(par.add_run(), size, True, color, italic); par.runs[-1].text = tok[2:-2]
        elif tok.startswith('!!'):
            style_run(par.add_run(), size, True, BLUE, italic); par.runs[-1].text = tok[2:-2]
        elif tok.startswith('^^'):
            style_run(par.add_run(), size, True, RED, italic); par.runs[-1].text = tok[2:-2]
        else:
            style_run(par.add_run(), size, bold, color, italic); par.runs[-1].text = tok


def set_bullet(par, indent=0.2):
    pPr = par._p.get_or_add_pPr()
    pPr.set('marL', str(Inches(indent))); pPr.set('indent', str(-Inches(indent)))
    bf = etree.SubElement(pPr, qn('a:buFont')); bf.set('typeface', 'Arial')
    bc = etree.SubElement(pPr, qn('a:buChar')); bc.set('char', '•')


def text(sl, x, y, w, h, paras, size=15, bold=False, color=BODY, align=L,
         anchor=MSO_ANCHOR.TOP, bullet=False, space=3, line=None, margin=0):
    tb = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    if isinstance(paras, str):
        paras = [paras]
    for i, t in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if line: p.line_spacing = line
        p.space_after = Pt(space)
        if bullet: set_bullet(p)
        add_runs(p, t, size, bold, color)
    return tb


def rect(sl, x, y, w, h, fill=PANEL, line=None, shape=MSO_SHAPE.RECTANGLE, lw=0.75):
    s = sl.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line); s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if s.has_text_frame: s.text_frame.text = ''
    return s


def head(sl, x, y, w, t, size=17):
    """파란 소제목 (상자 없이)"""
    return text(sl, x, y, w, 0.4, t, size=size, bold=True, color=BODY)


def panel(sl, x, y, w, h, title, body, size=14.5, fill=PANEL, tsize=16.5, accent=False):
    rect(sl, x, y, w, h, fill, LINE if fill == 'FFFFFF' else None)
    if accent: rect(sl, x, y, 0.07, h, BLUE if accent is True else accent)
    text(sl, x + 0.22, y + 0.13, w - 0.4, 0.4, title, size=tsize, bold=True, color=BLUE if accent is True else BODY)
    if body:
        text(sl, x + 0.22, y + 0.58, w - 0.4, h - 0.66, body, size=size, bullet=True, space=3)


def pic(sl, path, x, y, w, h, line=LINE, fx=0.5, fy=0.5, fit=None):
    # fx, fy: which part to keep when cropping (0 = left/top, 1 = right/bottom)
    # fit: background color -> show the whole image inside the box instead of cropping
    iw, ih = Image.open(path).size
    tr, ir = w / h, iw / ih
    if fit:
        rect(sl, x, y, w, h, fit)
        bw, bh = (w, w / ir) if ir > tr else (h * ir, h)
        p = sl.shapes.add_picture(path, Inches(x + (w - bw) / 2), Inches(y + (h - bh) / 2), Inches(bw), Inches(bh))
        return p
    p = sl.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    if ir > tr:
        c = 1 - tr / ir; p.crop_left = c * fx; p.crop_right = c * (1 - fx)
    else:
        c = 1 - ir / tr; p.crop_top = c * fy; p.crop_bottom = c * (1 - fy)
    if line:
        p.line.color.rgb = rgb(line); p.line.width = Pt(0.75)
    return p


def cap(sl, x, y, w, t, size=13.5):
    text(sl, x, y, w, 0.35, t, size=size, color=MUTE)


def src(n): return os.path.join(SRC, n)
def gem(n): return os.path.join(ASSET, n + '.jpg')


def badge(sl, x, y, n, d=0.4, fill='111827', size=14, color='FFFFFF'):
    s = rect(sl, x, y, d, d, fill, shape=MSO_SHAPE.OVAL)
    tf = s.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MID
    p = tf.paragraphs[0]; p.alignment = C
    style_run(p.add_run(), size, True, color); p.runs[0].text = str(n)


def chip(sl, x, y, w, label, fill='4B5563', color='FFFFFF', size=13, h=0.32):
    s = rect(sl, x, y, w, h, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    tf = s.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MID
    p = tf.paragraphs[0]; p.alignment = C
    style_run(p.add_run(), size, True, color); p.runs[0].text = label


def arrow(sl, x, y, w=0.3, h=0.4, size=16):
    text(sl, x, y, w, h, '→', size=size, bold=True, color=MUTE, align=C, anchor=MID)


def stat(sl, x, y, w, h, label, big, lines=None, bsize=40, color=BLUE, fill=PANEL):
    rect(sl, x, y, w, h, fill)
    text(sl, x + 0.22, y + 0.12, w - 0.4, 0.38, label, size=14.5, bold=True, color=SUB)
    text(sl, x + 0.22, y + 0.5, w - 0.4, bsize / 72 * 1.35, big, size=bsize, bold=True, color=color)
    if lines:
        ly = y + 0.5 + bsize / 72 * 1.35
        text(sl, x + 0.22, ly, w - 0.4, y + h - ly - 0.08, lines, size=14.5, color=SUB, bullet=True, space=3)


def _cell_border(cell, color=LINE, w=9525):
    tcPr = cell._tc.get_or_add_tcPr()
    for ch in list(tcPr):
        if ch.tag in (qn('a:lnL'), qn('a:lnR'), qn('a:lnT'), qn('a:lnB'), qn('a:solidFill'), qn('a:noFill')):
            tcPr.remove(ch)
    for i, tag in enumerate(('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB')):
        ln = etree.Element(qn(tag), w=str(w))
        sf = etree.SubElement(ln, qn('a:solidFill')); etree.SubElement(sf, qn('a:srgbClr'), val=color)
        tcPr.insert(i, ln)


def table(sl, x, y, w, colw, rows, size=14, row_h=0.5, head_h=0.46, bold_first_col=True,
          align=None, last_bold=False, fills=None):
    nr, nc = len(rows), len(rows[0])
    gf = sl.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(head_h + row_h * (nr - 1)))
    tbl = gf.table
    tblPr = tbl._tbl.tblPr
    for a in ('firstRow', 'bandRow'):
        tblPr.set(a, '0')
    sid = tblPr.find(qn('a:tableStyleId'))
    if sid is not None: tblPr.remove(sid)
    tot = sum(colw)
    for i, cw in enumerate(colw):
        tbl.columns[i].width = Inches(w * cw / tot)
    for r in range(nr):
        tbl.rows[r].height = Inches(head_h if r == 0 else row_h)
        for c in range(nc):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.09)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MID
            tf = cell.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = (align[c] if align else L) if r else C
            b = r == 0 or (bold_first_col and c == 0) or (last_bold and r == nr - 1)
            add_runs(p, str(rows[r][c]), size, b, BODY)
            _cell_border(cell)
            fill = HEADF if r == 0 else (PANEL if (bold_first_col and c == 0) or (last_bold and r == nr - 1) else 'FFFFFF')
            if fills and (r, c) in fills: fill = fills[(r, c)]
            cell.fill.solid(); cell.fill.fore_color.rgb = rgb(fill)
    return gf


def bar_chart(sl, x, y, w, h, cats, vals, title, fmt='0"%"', colors=None, maxv=100):
    cd = CategoryChartData(); cd.categories = cats; cd.add_series('값', vals)
    gf = sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.has_title = True; ch.chart_title.text_frame.text = title
    for r in ch.chart_title.text_frame.paragraphs[0].runs: style_run(r, 14, True, BODY)
    ch.has_legend = False
    ch.font.size = Pt(13); ch.font.name = FONT
    va = ch.value_axis; va.maximum_scale = maxv; va.minimum_scale = 0
    va.has_major_gridlines = False; va.visible = False
    ca = ch.category_axis; ca.tick_labels.font.size = Pt(13); ca.format.line.color.rgb = rgb(LINE)
    pl = ch.plots[0]; pl.gap_width = 60; pl.has_data_labels = True
    dl = pl.data_labels; dl.number_format = fmt; dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END; dl.font.size = Pt(15); dl.font.bold = True
    ser = pl.series[0]
    for i, _ in enumerate(cats):
        pt = ser.points[i]; pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb((colors or ['CBD2DC'] * len(cats))[i])
    return gf


def movie(sl, vid, poster, x, y, w, crop):
    l, t, r, b = crop
    vh = w * (1080 * (1 - t - b)) / (1920 * (1 - l - r))
    mv = sl.shapes.add_movie(src(vid), Inches(x), Inches(y), Inches(w), Inches(vh),
                             poster_frame_image=src(poster), mime_type='video/mp4')
    mv.crop_left, mv.crop_top, mv.crop_right, mv.crop_bottom = l, t, r, b
    mv.line.color.rgb = rgb(LINE); mv.line.width = Pt(0.75)
    return vh


# ---------------------------------------------------------------- 슬라이드 틀
def NN(*keys):
    return '\n\n'.join(NOTES[str(k)] for k in keys if NOTES.get(str(k)))


def new_slide(title, tag, msg, notes=''):
    sl = prs.slides.add_slide(LAYOUT)
    for ph in list(sl.placeholders):
        ph._element.getparent().remove(ph._element)
    page_no[0] += 1
    text(sl, X0, 0.3, 15.0, 0.7, title, size=30, bold=True, color='111827').name = 'SlideTitle'
    text(sl, 15.5, 0.47, 3.95, 0.4, tag, size=14, color=MUTE, align=R_).name = 'SecTag'
    ln = sl.shapes.add_connector(1, Inches(X0), Inches(1.06), Inches(XR), Inches(1.06))
    ln.line.color.rgb = rgb(BLUE); ln.line.width = Pt(1.25)
    if msg:
        text(sl, X0, 1.16, W, 0.45, msg, size=16.5, color=SUB)
    sl.shapes.add_picture(src('logo_footer.png'), Inches(X0), Inches(10.7), Inches(0.33), Inches(0.31))
    text(sl, 0.98, 10.74, 12.0, 0.3, '2026  FOUNDREAMER 인턴십  |  PI 발표  |  ACT 기반 웨어하우스 관리 시스템',
         size=11, color=MUTE).name = 'Footer'
    text(sl, 18.45, 10.74, 1.0, 0.3, str(page_no[0]), size=11, color=MUTE, align=R_).name = 'PageNo'
    if notes:
        sl.notes_slide.notes_text_frame.text = notes
    return sl


def set_shape_text(sh, t):
    p = sh.text_frame.paragraphs[0]
    p.runs[0].text = t
    for r in p.runs[1:]: r._r.getparent().remove(r._r)
    for extra in sh.text_frame.paragraphs[1:]: extra._p.getparent().remove(extra._p)


# ================================================================ 1. 표지 (템플릿 1장 그대로)
cover = prs.slides[0]
COVER_TXT = {
    'Text 1': '부산대학교 AI융합교육원 인턴십  |  Physical AI 프로젝트 (LeRobot SO-101)',
    'Text 2': 'ACT 기반 웨어하우스 관리 시스템',
    'Text 3': '창고 분류 작업용 학습형 로봇팔',
    'Text 4': 'SO-101 로봇팔, YOLO 물품 인식, ACT 모방학습, 웹 관제  |  PI 발표',
    'Text 5': '발표  김태익  |  팀원  정의찬, 지동현',
    'Text 6': '발표일  2026. 12. 4.',
    'Text 7': '2026  FOUNDREAMER  인턴십  |  Physical AI 프로젝트 PI 발표',
}
for sh in cover.shapes:
    if sh.name in COVER_TXT and sh.has_text_frame:
        set_shape_text(sh, COVER_TXT[sh.name])
cover.notes_slide.notes_text_frame.text = NN(1)

# ================================================================ 2. 문제
sl = new_slide('문제', '01  문제',
               '품목이 바뀔 때마다 재프로그래밍이 필요해 다품종 소량 창고의 피킹은 아직 수작업', NN(3))
RH, RG = 2.68, 0.16
rows2 = [(gem('g1_problem'), '현황: 피킹은 대부분 사람이 직접 수행',
          ['입고 분류와 피킹이 창고 작업에서 큰 비중을 차지', '피킹 비용은 창고 운영비의 **최대 55%**¹',
           '품목이 많고 자주 바뀌는 현장일수록 사람 손에 의존']),
         (gem('g2_rulerobot'), '기존 자동화의 한계: 품목마다 재프로그래밍',
          ['규칙 기반 로봇은 잡는 위치와 경로를 엔지니어가 설계', '품목이 바뀌면 재프로그래밍과 재시험 필요',
           '변경 비용이 커서 소량 다품종 현장은 도입이 어려움']),
         (gem('g3_teach'), '학습형 로봇의 필요성: 시연으로 가르침',
          ['사람 시연만으로 동작을 학습해 품목/위치 변화에 대응', '새 품목은 사진 라벨링과 시연 5~10회로 추가',
           '저가 로봇팔(SO-101, 약 30~55만 원)로 중소 현장 도입 가능'])]
for i, (im, h, b) in enumerate(rows2):
    y = Y0 + i * (RH + RG)
    rect(sl, X0, y, 12.55, RH, 'FFFFFF', LINE)
    pic(sl, im, X0, y, 4.0, RH, line=None)
    badge(sl, X0 + 4.25, y + 0.2, i + 1, fill=(BP[0], BP[1], BP[4])[i])
    text(sl, X0 + 4.8, y + 0.15, 7.6, 0.45, h, size=18.5, bold=True)
    text(sl, X0 + 4.3, y + 0.8, 8.1, RH - 0.85, b, size=16, bullet=True, space=7)
RX, RW = 13.3, 6.15
rect(sl, RX, Y0, RW, 6.08, PANEL)
text(sl, RX + 0.25, Y0 + 0.15, RW - 0.4, 0.4, '숫자로 본 현황', size=16.5, bold=True, color=BODY)
kp = [('^^55%^^', '창고 운영비 중 피킹 비용 (최대)¹'), ('{{C2410C:매번}}', '품목 변경 시 규칙 기반 로봇 재프로그래밍'),
      ('{{1E7A3C:30~55만 원}}', 'SO-101 로봇팔 키트 가격 (리더 + 팔로워)')]
for i, (big, lab) in enumerate(kp):
    ky = Y0 + 0.62 + i * 1.8
    text(sl, RX + 0.25, ky, RW - 0.4, 0.8, big, size=36, bold=True)
    text(sl, RX + 0.25, ky + 0.85, RW - 0.4, 0.45, lab, size=15, color=SUB)
    if i < 2:
        ln = sl.shapes.add_connector(1, Inches(RX + 0.25), Inches(ky + 1.55), Inches(RX + RW - 0.25), Inches(ky + 1.55))
        ln.line.color.rgb = rgb(LINE); ln.line.width = Pt(0.75)
panel(sl, RX, Y0 + 6.23, RW, 2.12, '요약',
      None, fill=TINT, accent=True)
text(sl, RX + 0.25, Y0 + 6.78, RW - 0.45, 1.5,
     '품목이 자주 바뀌는 현장에는 !!프로그래밍 없이 가르칠 수 있는 로봇!!이 필요', size=17, line=1.15)
text(sl, X0, 10.22, W, 0.25,
     '¹ de Koster, Le-Duc, Roodbergen (2007), Design and control of warehouse order picking: A literature review, EJOR 182(2)',
     size=11.5, color=MUTE)

# ================================================================ 3. 해결 방안 + 제품 구성
sl = new_slide('해결 방안 및 제품 구성', '02  해결',
               '사람의 시연을 학습해 인식(YOLO), 작업 판단, 파지(ACT)를 수행하는 구조, 카메라 2대와 노트북 한 대로 동작',
               NN(4, 5))
rect(sl, X0, Y0, W, 0.82, TINT); rect(sl, X0, Y0, 0.07, 0.82, BLUE)
text(sl, X0 + 0.25, Y0, 2.4, 0.82, '핵심 아이디어', size=16.5, bold=True, color=BLUE, anchor=MID)
text(sl, X0 + 2.7, Y0, W - 2.9, 0.82,
     '리더 팔로 사람이 몇십 번 시연하면, **ACT 모델이 카메라 영상만 보고 관절 동작을 직접 생성**하고 스스로 반복',
     size=15.5, anchor=MID)
LW = 11.35
head(sl, X0, 2.75, 6, '학습 과정')
text(sl, X0 + 4, 2.78, LW - 4, 0.35, '수집, 학습, 추론, 평가/보강 반복', size=14, color=MUTE, align=R_)
steps = [('s25_9.jpg', '1. 환경 구성', ['캘리브레이션,', '카메라 2대']),
         ('s25_11.jpg', '2. 인식 데이터', '사진 250장 라벨링, YOLO 학습'),
         ('s25_13.jpg', '3. 시연 수집', '물체 5종 × 100여 회 녹화'),
         ('s25_15.jpg', '4. ACT 학습', 'GPU 서버 학습, CPU 실행'),
         ('s27_8.jpg', '5. 평가, 보강', '9칸 평가, 실패 위치 보강')]
bw = (LW - 4 * 0.14) / 5
for i, (im, h, d) in enumerate(steps):
    bx = X0 + i * (bw + 0.14)
    rect(sl, bx, 3.18, bw, 3.0, PANEL); rect(sl, bx, 6.12, bw, 0.06, BP[i])
    pic(sl, src(im), bx, 3.18, bw, 1.55, line=None, fit='FFFFFF' if im == 's27_8.jpg' else None)
    text(sl, bx + 0.12, 4.8, bw - 0.2, 0.4, h, size=15, bold=True)
    text(sl, bx + 0.12, 5.2, bw - 0.2, 0.95, d, size=14)
head(sl, X0, 6.33, 6, '동작 흐름')
flow = [('s04_23.jpg', '카메라 2대', '작업대, 손목 시점'), ('s04_24.jpg', 'YOLO 인식', '물품 종류, 위치'),
        ('s04_25.jpg', '작업 선택', '순서, 분류함, 재시도'), ('s04_26.jpg', 'ACT 모델', '시연으로 배운 집기'),
        ('s04_27.jpg', '로봇팔', '분류함으로 이송')]
for i, (im, h, d) in enumerate(flow):
    fx = X0 + i * (bw + 0.14)
    pic(sl, src(im), fx, 6.76, bw, 1.32)
    rect(sl, fx, 8.12, bw, 0.9, TINT if i == 3 else PANEL)
    text(sl, fx, 8.15, bw, 0.4, h, size=14.5, bold=True, color=BLUE if i == 3 else BODY, align=C)
    text(sl, fx, 8.55, bw, 0.4, d, size=14, align=C)
rect(sl, X0, 9.15, LW, 1.35, PANEL); rect(sl, X0, 9.15, 0.07, 1.35, BP[1])
text(sl, X0 + 0.25, 9.15, 3.4, 1.35, '웹 관제\n(노트북, 휴대폰)', size=16, bold=True, anchor=MID)
text(sl, X0 + 3.6, 9.15, LW - 3.8, 1.35, ['시작, 일시정지, 중지, 비상정지, 품목/분류함 설정', '작업 기록 확인, WMS 연동 API (다음 단계)'],
     size=15, anchor=MID, space=2)
RX = X0 + LW + 0.25; RW = XR - RX
head(sl, RX, 2.75, 6, '구성 요소')
rows = [['구분', '구성'],
        ['H/W', 'SO-101 리더/팔로워, USB 카메라 2대, 노트북'],
        ['수집 S/W', 'LeRobot 원격 조종, 녹화 도구, 품목 추가 도구'],
        ['데이터셋', 'YOLO 사진 250장+, 시연 5종 × 100여 회'],
        ['모델', 'YOLO, 물체별 ACT, 추가 학습 약 1.5시간'],
        ['추론 S/W', '작업 선택, 배경 가림, 다음 동작 미리 계산'],
        ['모니터링', '웹 대시보드, 작업 기록, 9칸 평가 화면']]
table(sl, RX, 3.18, RW, [1.45, 5.9], rows, size=14.5, row_h=0.43, head_h=0.42, align=[C, L])
panel(sl, RX, 6.33, RW, 1.67, 'AI 적용 포인트',
      ['YOLO: 카메라 영상으로 물품 종류, 위치 파악', 'ACT: 카메라 2대 + 관절 6축 입력, 관절 목표값 출력',
       '좌표 접근 + ACT 파지로 위치 변화 대응'], size=14.5, accent=BP[3])
panel(sl, RX, 8.12, RW, 2.38, '안전 및 제약',
      ['비상정지는 그 자세로 즉시 정지, 관절 속도 상한', '키 큰 물체부터 집어 충돌 방지, 처음 1초 저속',
       '무겁거나 큰 물품 제외, 반복 실패 시 사람에게 전달'], size=14.5, accent=BP[4])

# ================================================================ 4. 주요 기능 + 웹 관제
RW4 = XR - (X0 + 11.5 + 0.25)
sl = new_slide('주요 기능 및 웹 관제', '03  기능',
               '인식부터 비상정지까지 7개 동작 구현 완료, 웹 관제 화면 하나에서 시작/정지와 작업 기록을 확인', NN(6, 8))
LW = 11.5
rows = [['No.', '기능', '설명', '현재 결과', '상태'],
        ['1', '물품 인식', '작업대 물품 종류, 위치 탐지', '8종 인식 (물병 0.95, 펜 0.89)', '{{1E7A3C:완료}}'],
        ['2', '작업 선택', '집을 순서, 분류함 결정', '물병, 테이프, 지우개, 펜, 종이 순', '{{1E7A3C:완료}}'],
        ['3', '접근', '물체 앞까지 이동', '펜 3/9 → 6/9, 종이 1/9 → 8/9', '{{1E7A3C:완료}}'],
        ['4', '파지', 'ACT 모델로 집어 들기', '작업 구역 기준 30/33 (91%)', '{{1E7A3C:완료}}'],
        ['5', '이송, 투입', '해당 분류함으로 이동, 놓기', '부품 3종 수거함 분류', '{{1E7A3C:완료}}'],
        ['6', '실패 재시도', '놓치면 재시도, 반복 실패 시 알림', '대시보드 주의 알림', '{{1E7A3C:완료}}'],
        ['7', '비상정지', '누르면 그 자세로 즉시 정지', '시연 영상 2', '{{1E7A3C:완료}}'],
        ['8', 'WMS 연동', '처리 기록을 창고 시스템으로 전송', '-', '{{C2410C:예정}}']]
table(sl, X0, Y0, LW, [0.55, 1.55, 3.7, 3.85, 0.85], rows, size=14.5, row_h=(RW4 * 1536 / 2732 - 0.44) / 8, head_h=0.44,
      align=[C, L, L, L, C])
fr = [('h_pick.jpg', '1. 인식, 집기'), ('h_binA.jpg', '2. 부품 A 수거함 이송'),
      ('h_binC.jpg', '3. 긴 부품 C 투입'), ('h_estop.jpg', '4. 비상정지')]
fw = (LW - 3 * 0.15) / 4
for i, (im, c_) in enumerate(fr):
    fx = X0 + i * (fw + 0.15)
    pic(sl, src(im), fx, Y0 + RW4 * 1536 / 2732 + 0.15, fw, 1.8)
    text(sl, fx, Y0 + RW4 * 1536 / 2732 + 1.98, fw, 0.35, c_, size=14.5, bold=True)
DG = 0.1; DRH = (YB - (Y0 + RW4 * 1536 / 2732 + 0.15) + DG) / 5
DBY = Y0 + RW4 * 1536 / 2732 + 0.15 + 3 * DRH
head(sl, X0, DBY - 0.45, 6, '운영자의 하루')
day = [('품목 등록', '품목 추가 도구로 시연 녹화, 학습'), ('작업 시작', '휴대폰/웹에서 분류 규칙 선택'),
       ('자동 분류', '키 큰 물품부터, 실패 시 재시도'), ('예외 처리', '못 집은 물품 알림, 위험 시 비상정지'),
       ('기록', '처리 수, 실패 기록 (WMS는 연동 후)')]
dw = (LW - 4 * 0.12) / 5
for i, (h, d) in enumerate(day):
    dx = X0 + i * (dw + 0.12)
    rect(sl, dx, DBY, dw, YB - DBY, PANEL); rect(sl, dx, DBY, dw, 0.06, BP[i])
    text(sl, dx + 0.12, DBY + 0.1, dw - 0.2, 0.38, f'{i + 1}. {h}', size=14.5, bold=True)
    text(sl, dx + 0.12, DBY + 0.55, dw - 0.2, YB - DBY - 0.6, d, size=14.5)
RX = X0 + LW + 0.25; RW = XR - RX
DH = RW * 1536 / 2732
pic(sl, src('s11_5.png'), RX, Y0, RW, DH)
for n, (fx, fy) in enumerate([(0.30, 0.10), (0.30, 0.60), (0.935, 0.095), (0.935, 0.425), (0.935, 0.835)], 1):
    badge(sl, RX + fx * RW - 0.2, Y0 + fy * DH - 0.2, n, 0.4, size=14, fill=BP[n - 1])
desc = [('카메라 2대 실시간', '작업대, 손목 시점, YOLO 인식 결과 표시'),
        ('작업 기록', '시작, 완료, 실패, 재시도 이력과 오류 필터'),
        ('상태, 숫자', '정리 완료, 직접 정리 필요, 남은 물건 수'),
        ('조작', '정리 시작, 일시정지, 계속, 중지(처음 자세)'),
        ('비상정지', '누르는 즉시 그 자세로 정지, 확인 후 재시작')]
ty = Y0 + DH + 0.15
rh = DRH
for i, (h, d) in enumerate(desc):
    yy = ty + i * rh
    rect(sl, RX, yy, RW, rh - DG, PANEL)
    badge(sl, RX + 0.15, yy + (rh - DG) / 2 - 0.19, i + 1, 0.38, size=14, fill=BP[i])
    text(sl, RX + 0.7, yy, 2.2, rh - DG, h, size=14.5, bold=True, anchor=MID)
    text(sl, RX + 2.85, yy, RW - 2.95, rh - DG, d, size=14, anchor=MID)

# ================================================================ 5. 유스케이스 + 기대효과
sl = new_slide('적용 현장 및 기대효과', '04  활용',
               '작은 물품을 종류별로 나누는 작업이면 창고, 공장, 사무실 어디든 같은 구조로 적용 가능', NN(7, 16))
ucs = [('s06_4.png', '혼합 부품 분류', True, [('상황', '나사, 너트, 브래킷 혼합 입고'), ('로봇', '종류 인식 후 수거함 이송'), ('결과', '못 집은 부품만 알림')], '계단형 부품 3종 18/18'),
       ('s07_4.png', '사무/연구실 정리', True, [('상황', '테이프, 펜, 지우개, 물병 산재'), ('로봇', '키 큰 물품부터 수거'), ('결과', '무인 정리, 결과 웹 표시')], '프로토타입 실물 시연 가능'),
       ('s08_4.png', '조립 부품 키팅', False, [('상황', '제품마다 부품 조합 상이'), ('로봇', '작업 지시대로 키트 투입'), ('결과', '작업자는 조립만 수행')], '필요: 작은 부품, 수량 세기'),
       ('s09_4.png', '반품 재분류', False, [('상황', '혼합 반품 상자 적재'), ('로봇', '하나씩 인식 후 분류'), ('결과', '재입고 준비, 처리 수 기록')], '필요: 손상 판별, WMS 연동')]
uw = (W - 3 * 0.18) / 4
for i, (im, h, done, b, now) in enumerate(ucs):
    ux = X0 + i * (uw + 0.18)
    rect(sl, ux, Y0, uw, 4.85, PANEL)
    pic(sl, src(im), ux, Y0, uw, 2.05, line=None)
    chip(sl, ux + 0.12, Y0 + 0.12, 1.15, '실증 완료' if done else '확장 과제',
         fill=BP[2] if done else BP[0], color='FFFFFF', size=12.5)
    text(sl, ux + 0.18, Y0 + 2.12, uw - 0.3, 0.42, f'{i + 1}. {h}', size=16.5, bold=True)
    for j, (lab, t) in enumerate(b):
        text(sl, ux + 0.18, Y0 + 2.6 + j * 0.45, 0.6, 0.4, lab, size=14.5, bold=True, color=MUTE)
        text(sl, ux + 0.8, Y0 + 2.6 + j * 0.45, uw - 0.9, 0.4, t, size=14.5)
    rect(sl, ux + 0.15, Y0 + 4.0, uw - 0.3, 0.7, 'FFFFFF'); rect(sl, ux + 0.15, Y0 + 4.0, 0.06, 0.7, BP[2] if done else BP[0])
    text(sl, ux + 0.28, Y0 + 4.0, uw - 0.5, 0.7, now, size=14.5, bold=True, anchor=MID)
head(sl, X0, 6.78, 6, '기대효과')
text(sl, X0 + 4, 6.8, W - 4, 0.35, '현장 이미지는 생성 이미지(활용 예시)', size=13.5, color=MUTE, align=R_)
eff = [('g4_sort', '다품종 소량 현장 자동화', ['필수 장비 35~60만 원', '현장 작업자가 시연으로 품목 추가', '사무용품에서 공장 부품으로 같은 구조 재사용', '품목 변경 시 녹화와 추가 학습 약 1.5시간']),
       ('g5_dashboard', '웹 관제, 작업 기록 활용', ['노트북/휴대폰에서 시작, 정지', '처리 수, 실패 기록을 데이터 보강에 활용', '못 집은 물품만 사람에게 전달', '위험하면 비상정지, 확인 후 재시작']),
       ('g6_scale', '현장 변화와 확산', ['반복 분류는 로봇, 작업자는 예외 처리', 'WMS 연동으로 입출고 기록 자동 반영', '키팅, 반품 재분류로 작업 확장', '여러 대 동시 운영'])]
ew = (W - 2 * 0.18) / 3
for i, (g, h, b) in enumerate(eff):
    ex = X0 + i * (ew + 0.18)
    rect(sl, ex, 7.2, ew, 3.3, PANEL)
    pic(sl, gem(g), ex, 7.2, 2.35, 3.3, line=None); rect(sl, ex + 2.35, 7.2, ew - 2.35, 0.06, BP[i + 1])
    text(sl, ex + 2.5, 7.32, ew - 2.6, 0.45, h, size=16, bold=True)
    text(sl, ex + 2.5, 7.85, ew - 2.6, 2.6, b, size=14.5, bullet=True, space=5)

# ================================================================ 6. 확장성
sl = new_slide('확장성: 새 품목 추가', '04  활용',
               '사진 라벨링과 시연 5~10회면 새 품목 추가, 공장 부품 3종으로 8/9 ~ 9/9 확인', NN(9))
TX, TY, TH = X0, Y0, 8.3
TW = TH * 1480 / 1260
CC = (1 - (TW / TH) / (1480 / 1260)) / 2
pic(sl, src('s13_5.jpg'), TX, TY, TW, TH)
for n, (fx, fy) in enumerate([((0.13 - CC) / (1 - 2 * CC), 0.12), ((0.12 - CC) / (1 - 2 * CC), 0.47),
                              ((0.82 - CC) / (1 - 2 * CC), 0.30)], 1):
    badge(sl, TX + fx * TW, TY + fy * TH, n, 0.44)
cap(sl, TX, TY + TH + 0.05, TW, '품목 추가 도구: 9칸 평가 (펜 6/9)   1. 4단계 탭   2. 칸별 결과 즉시 표시   3. 평가 시작')
RX = TX + TW + 0.25; RW = XR - RX
stg = [('1단계 (항상)', '라벨링으로 인식 추가', ['새 품목 사진 라벨링 후 YOLO 추가 학습', '부품: 종류당 45장']),
       ('2단계 (필요 시)', '시연으로 집기 추가', ['기존 모델에서 추가 학습', '부품: 종류당 시연 5개로 8/9']),
       ('3단계', '설정에서 등록', ['분류함, 집는 순서, 집는 방법', '(전체 ACT 또는 접근 + ACT) 지정'])]
sw = (RW - 2 * 0.15) / 3
for i, (k, h, b) in enumerate(stg):
    sx = RX + i * (sw + 0.15)
    rect(sl, sx, Y0, sw, 2.65, PANEL)
    chip(sl, sx + 0.18, Y0 + 0.15, 1.75, k, size=13, fill=BP[i])
    text(sl, sx + 0.18, Y0 + 0.58, sw - 0.3, 0.45, h, size=15.5, bold=True)
    text(sl, sx + 0.18, Y0 + 1.1, sw - 0.3, 1.5, b, size=14, bullet=True)
rect(sl, RX, 4.58, RW, 1.62, PANEL)
text(sl, RX + 0.2, 4.66, 8, 0.4, '품목 추가 도구 4단계 (화면 하나로 안내)', size=15.5, bold=True)
tool = [('준비', ['카메라 번호,', '구도 확인']), ('시연 녹화', ['부족한 칸', '골라 녹화']), ('학습', ['대기 자르기,', '추가 학습']), ('평가', ['9칸 시험,', '결과 즉시 표시'])]
tw = (RW - 0.4) / 4
for i, (h, d) in enumerate(tool):
    tx = RX + 0.2 + i * tw
    text(sl, tx, 5.12, tw - 0.1, 0.4, f'{i + 1}. {h}', size=14.5, bold=True)
    text(sl, tx, 5.5, tw - 0.1, 0.65, d, size=14, space=0)
bar_chart(sl, RX, 6.35, RW - 3.55, 4.15, ['시연 5개', '시연 10개', '시연 15개'], [8 / 9 * 100, 100, 8 / 9 * 100],
          '종류당 시연 수별 성공률 (부품 3종, 9회)', colors=['CBD2DC', BLUE, 'CBD2DC'], maxv=120)
stat(sl, XR - 3.4, 6.35, 3.4, 4.15, '검증 결과', '8/9', ['시연 5개로도 8/9', '5, 10, 15개: 8/9, 9/9, 8/9', '투입 구역 안 기준'], bsize=44)

# ================================================================ 7. 성과
sl = new_slide('성과', '05  성과',
               '정해진 작업 구역 기준 집기 성공률 91% (30/33), 좌표 접근 도입 후 같은 9칸 성공률 39%에서 67%로 향상',
               NN(10, 11))
stat(sl, X0, Y0, 4.3, 3.05, '작업 구역 기준 집기 성공률', '91%', ['30/33 시도', '사무용품 가운데 열 12/15', '부품 투입 구역 18/18'], bsize=48)
rows = [['지표', '결과', '측정 방법'],
        ['작업 구역 기준 성공률', '!!91%!! (30/33)', '가운데 열 + 부품 투입 구역'],
        ['작업대 전체 9칸 성공률', '!!67%!! (30/45)', '사무용품 5종 × 9칸, 11/27'],
        ['1개 집어 드는 시간', '약 **11초** (7~16초)', '11/27 성공 39회 중앙값'],
        ['처리 품목', '**8종**', '사무용품 5 + 공장 부품 3'],
        ['새 품목 추가', '시연 5개로 **8/9**', '공장 부품 3종, 종류당']]
table(sl, X0 + 4.45, Y0, 8.2, [2.6, 2.1, 3.5], rows, size=14.5, row_h=0.52, head_h=0.45, align=[L, L, L])
bar_chart(sl, 13.4, Y0, XR - 13.4, 3.05, ['ACT 기준\n(11/6)', '시연 재생\nkNN (11/13)', '최종 모델\n(11/27)'], [39, 58, 67],
          '같은 9칸 성공률 (사무용품 5종)', colors=['CBD2DC', '9CA3AF', BLUE], maxv=85)
head(sl, X0, 5.0, 8, '위치별 집기 (같은 9칸)')
rows = [['물체', 'ACT 기준\n(11/6)', '시연 재생\nkNN (11/13)', '최종 모델\n(11/27)', '집는 방법'],
        ['물병', '8/12', '6/9', '**7/9**', '전체 ACT'],
        ['지우개', '6/12', '5/9', '**6/9**', '접근 + ACT'],
        ['테이프', '2/9', '2/9', '**3/9**', '접근 + 좌우 묶기'],
        ['펜', '3/9', '6/9', '**6/9**', '접근 + ACT'],
        ['종이', '1/9', '7/9', '**8/9**', '접근 + 좌우 묶기'],
        ['합계', '20/51 (39%)', '26/45 (58%)', '!!30/45 (67%)!!', '']]
table(sl, X0, 5.42, 9.1, [1.2, 1.75, 1.95, 1.95, 2.25], rows, size=14.5, row_h=0.42, head_h=0.66, align=[C, C, C, C, L], last_bold=True)
panel(sl, X0, 8.75, 9.1, 1.75, '해석',
      ['좌표 접근(접근 + ACT)으로 펜 3/9 → 6/9, 종이 1/9 → 8/9', 'kNN은 시연과 10px 이내 15/18, 17px 초과 5/12, 시연 사이 위치 보간 불가'],
      size=14.5, accent=BP[2])
IX = X0 + 9.3
head(sl, IX, 5.0, 8, '실패 위치 분석')
pic(sl, src('s27_8.jpg'), IX, 5.42, 5.6, 2.88)
cap(sl, IX, 8.33, 5.6, '5종 실패 지도: 빨간 X = 로봇 실패 위치')
pic(sl, src('s27_5.jpg'), IX + 5.75, 5.42, XR - IX - 5.75, 2.88)
cap(sl, IX + 5.75, 8.33, XR - IX - 5.75, '시연 위치 지도: 붉은 칸 = 시연 부족')
panel(sl, IX, 8.75, XR - IX, 1.75, '남은 실패',
      ['실패는 시연이 부족한 가장자리에 집중, 시연 보강으로 개선 여지', '테이프 3/9로 가장 낮음 (한계 및 향후 과제 참고)',
       '실패 칸과 시연 부족 칸부터 시연 추가 후 재측정'], size=14.5, accent=BP[4])

# ================================================================ 8. 시연
sl = new_slide('시연: 부품 분류와 비상정지', '05  성과',
               '실제 운영 화면 녹화. 부품을 종류별 수거함으로 옮기고, 비상정지를 누르면 그 자세로 즉시 정지', NN(12, 13))
VW = (W - 0.25) / 2
for k, (title, vid, poster, crop, sc) in enumerate([
        ('시연 1: 부품 분류 (2배속)', 's20_video.mp4', 'p_s20.png', (0.035, 0.14, 0.035, 0.082),
         [('0:04', '짧은 부품 인식, 집기'), ('0:10', '부품 A 수거함 이송'), ('0:16', '중간 부품 인식, 집기'),
          ('0:20', '부품 B 수거함 이송'), ('0:26', '긴 부품 인식, 집기'), ('0:34', '부품 C 이송 후 복귀')]),
        ('시연 2: 비상정지', 's21_video.mp4', 'p_s21.png', (0.035, 0.148, 0.035, 0.074),
         [('0:00', '종이 집기 시작'), ('0:04', '비상정지 버튼 누름'), ('0:06', '그 자세로 즉시 정지'),
          ('0:08', '"물건을 놓을까요?" 확인'), ('0:14', '"다시 정리할까요?" 확인'), ('0:16', '처음 자세로 복귀')])]):
    vx = X0 + k * (VW + 0.25)
    head(sl, vx, Y0, VW, title)
    vh = movie(sl, vid, poster, vx, Y0 + 0.45, VW, crop)
    ty = Y0 + 0.45 + vh + 0.15
    rect(sl, vx, ty, VW, 9.3 - ty, PANEL)
    rh = (9.3 - ty - 0.2) / 3
    for j, (t, d) in enumerate(sc):
        cx, cy = vx + 0.2 + (j % 2) * (VW / 2), ty + 0.1 + (j // 2) * rh
        text(sl, cx, cy, 0.8, rh, t, size=15, bold=True, color=MUTE, anchor=MID)
        text(sl, cx + 0.8, cy, VW / 2 - 1.1, rh, d, size=14.5, anchor=MID)
rect(sl, X0, 9.45, W, 1.05, PANEL); rect(sl, X0, 9.45, 0.07, 1.05, BP[4])
text(sl, X0 + 0.25, 9.45, 2.8, 1.05, '안전 정지 3단계', size=16, bold=True, anchor=MID)
text(sl, X0 + 3.1, 9.45, W - 3.3, 1.05,
     '{{B45309:일시정지}}: 지금 집던 물품까지     {{C2410C:중지}}: 바로 처음 자세로     {{D7342B:비상정지}}: 그 자세로 즉시 정지',
     size=15, anchor=MID)

# ================================================================ 9. 도입 비용 + 사람 비교
HUMAN_NOTE = ('사람이 하는 편이 빠르지 않느냐고 물으시면: 한 번 정리만 보면 맞습니다. 지금은 1개 집는 데 약 11초라 사람이 빠릅니다. '
              '다만 하루 1시간짜리 반복 분류도 근무일 약 250일이면 1년에 약 250시간입니다(가정치). 로봇은 그 반복을 맡고 사람은 못 집은 물품만 처리합니다. '
              '속도는 다음 단계에서 시간당 처리 개수를 사람과 같은 조건으로 측정해 비교하겠습니다. 수거함 이동까지 포함한 시간은 아직 측정하지 않았습니다.')
sl = new_slide('도입 사양 및 비용', '06  도입',
               '장비비 약 35~60만 원으로 시작 가능, 1회 처리 속도는 사람이 빠르나 매일 반복되는 분류 시간 절감 효과 기대',
               NN(14) + '\n\n' + HUMAN_NOTE)
LW = 12.0
rows = [['구분', '항목', '내역', '수량', '금액'],
        ['H/W', '로봇팔 키트', 'SO-101 리더 + 팔로워', '1세트', '약 30~55만 원 ($220~400)'],
        ['H/W', 'USB 카메라', '작업대, 손목 시점', '2대', '약 5만 원'],
        ['선택', '노트북', '실행용, GPU 없이 CPU', '1대', '보유 장비 활용'],
        ['선택', 'GPU 서버', '학습용', '-', '클라우드 GPU 대체 가능'],
        ['합계', '필수 장비', '로봇팔 키트 + 카메라 2대', '', '!!약 35~60만 원!!']]
table(sl, X0, Y0, LW, [0.9, 1.6, 3.2, 0.9, 3.4], rows, size=14, row_h=0.5, head_h=0.45, align=[C, L, L, C, L], last_bold=True)
head(sl, X0, 4.85, 6, '새 품목 투입까지')
add = [('1. 인식', ['사진 라벨링 후 YOLO 추가', '(부품 종류당 45장)']), ('2. 시연', ['리더 팔로 5~10회 시연', '(1회 약 20초)']),
       ('3. 학습', ['기존 모델에 추가 학습', '(GPU 약 1.5시간)']), ('4. 투입', ['웹에서 분류함, 순서', '지정 후 운영'])]
aw = (LW - 3 * 0.14) / 4
for i, (h, d) in enumerate(add):
    ax = X0 + i * (aw + 0.14)
    rect(sl, ax, 5.27, aw, 1.4, PANEL); rect(sl, ax, 5.27, aw, 0.06, BP[i])
    text(sl, ax + 0.15, 5.33, aw - 0.25, 0.4, h, size=15, bold=True)
    text(sl, ax + 0.15, 5.73, aw - 0.3, 0.9, d, size=14, space=0)
head(sl, X0, 6.85, 8, '사람 작업과의 비교')
stat(sl, X0, 7.27, 3.9, 3.23, '1회 정리 기준', '약 11초/개', ['현재 속도는 사람이 더 빠름', '11/27 성공 39회 중앙값'], bsize=30, color=BODY)
stat(sl, X0 + 4.05, 7.27, 3.9, 3.23, '매일 반복 기준', '연 약 250시간', ['하루 1시간 × 근무일 250일', '가정치, 현장 물량 확인 필요'], bsize=30)
rect(sl, X0 + 8.1, 7.27, LW - 8.1, 3.23, PANEL)
text(sl, X0 + 8.3, 7.39, 3.5, 0.4, '역할 분담', size=14.5, bold=True, color=SUB)
text(sl, X0 + 8.3, 7.87, LW - 8.45, 2.55,
     ['!!로봇!!: 반복 분류, 재시도, 기록', '{{C2410C:사람}}: 못 집은 물품, 새 품목 시연'], size=15, bullet=True, space=10)
RX = X0 + LW + 0.25; RW = XR - RX
CBH = 0.45 + 5 * 0.5
rect(sl, RX, Y0, RW, CBH, TINT); rect(sl, RX, Y0, 0.07, CBH, BLUE)
text(sl, RX + 0.25, Y0 + 0.2, RW - 0.4, 0.38, '필수 장비비', size=15, bold=True, color=SUB)
text(sl, RX + 0.25, Y0 + 0.7, RW - 0.4, 0.95, '35~60만 원', size=44, bold=True, color=BLUE)
text(sl, RX + 0.25, Y0 + 1.8, RW - 0.4, 1.05, ['로봇팔 키트 + 카메라 2대', '설치/학습 인력 제외 (프로토타입 기준)'], size=14.5, color=SUB, bullet=True)
pic(sl, src('s25_9.jpg'), RX, 4.85, RW, 1.95, fy=1)
cap(sl, RX, 6.83, RW, '실제 작업 환경 (로봇팔, 카메라, 노트북)')
panel(sl, RX, 7.27, RW, 3.23, '다음 측정',
      ['같은 조건에서 사람과 로봇의 시간당 처리 개수 비교', '수거함 이동까지 포함한 사이클 시간 측정',
       '현장 하루 분류 물량 확인 후 절감 시간 재계산'], size=15, accent=BP[2])

# ================================================================ 10. 차별성
sl = new_slide('차별성: 규칙 기반 피킹 로봇과 비교', '06  도입',
               '속도와 정밀도는 규칙 기반 로봇이 앞서고, 품목이 자주 바뀌는 중소 현장은 본 시스템이 유리', NN(15))
pic(sl, gem('g2_rulerobot'), X0, Y0, 4.6, 2.55)
cap(sl, X0, Y0 + 2.58, 4.6, '규칙 기반: 티칭 펜던트 프로그래밍 (생성 이미지)')
pic(sl, src('h_cmp.jpg'), X0, Y0 + 3.0, 4.6, 2.55)
cap(sl, X0, Y0 + 5.58, 4.6, '본 시스템: 실제 운영 화면')
rows = [['항목', '규칙 기반 피킹 로봇', '본 시스템 (ACT 모방학습)'],
        ['대상 현장', '대형 물류센터, 고정 품목 라인', '품목이 자주 바뀌는 중소 현장'],
        ['도입 구성', '셀 구축, 시스템 연동 포함', '로봇팔 키트 + 카메라 2대, 필수 장비 35~60만 원'],
        ['새 품목 추가', '잡는 위치, 경로 재프로그래밍', '사진 라벨링 + 필요 시 종류당 시연 5~10개'],
        ['동작 만들기', '엔지니어가 경로 설계', '사람 시연에서 학습, 어려운 품목만 접근 방식 지정'],
        ['강점', '빠름, 정확함', '!!품목 변화에 빠른 대응, 저비용!!'],
        ['약점', '{{D7342B:품목 변경마다 비용 발생}}', '{{D7342B:속도, 정밀도 낮음, 작업 범위 좁음}}']]
TX = X0 + 4.8
table(sl, TX, Y0, XR - TX, [2.2, 4.8, 6.9], rows, size=15, row_h=0.885, head_h=0.5, fills={(0, 2): TINT})
pts = [('자동화', '현장 작업자가 품목 추가', ['코드 수정 대신 시연과 사진 라벨링', '종류당 시연 5~10회, 추가 학습 약 1.5시간', '공장 부품 3종 8/9 ~ 9/9 확인']),
       ('확장성', '다른 현장에 같은 구조 적용', ['사무용품에서 공장 부품으로 확장', '인식, 판단, 집기 구조 재사용', '키팅, 반품 재분류로 확장 가능']),
       ('운영', '웹 설정으로 작업 변경', ['품목, 순서, 분류함을 웹에서 변경', '못 집은 물품은 사람에게 전달', '비상정지, 관절 속도 상한으로 안전 관리'])]
pw = (W - 2 * 0.18) / 3
for i, (k, h, b) in enumerate(pts):
    px = X0 + i * (pw + 0.18)
    rect(sl, px, 7.75, pw, 2.75, PANEL)
    chip(sl, px + 0.2, 7.9, 1.05, k, size=13, fill=BP[i], h=0.42)
    text(sl, px + 1.4, 7.9, pw - 1.55, 0.42, h, size=16.5, bold=True, anchor=MID)
    text(sl, px + 0.2, 8.4, pw - 0.35, 2.05, b, size=15.5, bullet=True, space=6)

# ================================================================ 11. 추진 경과 + 한계
sl = new_slide('추진 경과 및 향후 과제', '07  일정',
               '10주 동안 설계부터 최종 측정까지 4단계로 진행, 약한 품목과 장면 변화는 시연 보강과 시뮬레이션 학습으로 대응 예정',
               NN(18, 17))
D0 = _dt.date(2026, 9, 14)
GX, NW = X0 + 2.5, 12
GW = XR - GX
def gx(m, d): return GX + (_dt.date(2026, m, d) - D0).days / 7 * (GW / NW)
text(sl, X0, Y0, 2.4, 0.4, '단계', size=14.5, bold=True, anchor=MID)
for w_ in range(NW):
    wd = D0 + _dt.timedelta(days=7 * w_)
    x = GX + w_ * GW / NW
    rect(sl, x, Y0, GW / NW - 0.03, 0.4, HEADF)
    text(sl, x, Y0, GW / NW, 0.4, f'{wd.month}/{wd.day}', size=13.5, bold=True, color=SUB, align=C, anchor=MID)
    if w_:
        ln = sl.shapes.add_connector(1, Inches(x), Inches(Y0 + 0.45), Inches(x), Inches(5.65))
        ln.line.color.rgb = rgb('E5E7EB'); ln.line.width = Pt(0.75)
hx = GX + GW / NW
rect(sl, hx, Y0 + 0.45, GW / NW - 0.03, 5.65 - Y0 - 0.45, 'F9FAFB')
text(sl, hx, 5.3, GW / NW, 0.3, '추석 연휴', size=11, color=MUTE, align=C)
phases = [('1. 설계', (9, 18), (10, 9), 'FDE68A', BODY, ['09/18 구동, 캘리브레이션', '10/02 인식 데이터 250장, YOLO']),
          ('2. 프로토타입', (10, 16), (11, 6), 'A5F3FC', BODY, ['10/16 녹화 도구, 시연 수집', '10/23 첫 자율 파지', '10/30 GPU 재학습, 웹 관제']),
          ('3. 평가, 확장', (11, 6), (11, 27), '93C5FD', BODY, ['11/06 9칸 평가, 시연 보강', '11/13 좌표 접근 + ACT', '11/20 실행 옵션, 물체별 방법']),
          ('4. 마무리', (11, 27), (12, 6), '86EFAC', BODY, ['11/27 최종 측정', '12/04 최종 발표'])]
for i, (lab, a, b, fill, col, items) in enumerate(phases):
    y = Y0 + 0.5 + i * 0.86
    rect(sl, X0, y, 2.4, 0.78, PANEL)
    text(sl, X0 + 0.15, y, 2.25, 0.78, lab, size=14.5, bold=True, anchor=MID)
    x1, x2 = gx(*a), gx(*b)
    rect(sl, x1, y, x2 - x1 - 0.05, 0.78, fill)
    text(sl, x1 + 0.1, y, x2 - x1 - 0.2, 0.78, items, size=14, color=col, anchor=MID, space=0)
head(sl, X0, 5.82, 8, '한계 및 향후 과제')
lim = [('물체별 편차', '불안정한 품목 존재', '테이프는 접근 방식으로도 3/9, 실패는 주로 가장자리', '가장자리 시연 보강, 시뮬레이션 학습'),
       ('환경', '장면 변화에 민감', '붙어 있는 부품, 낯선 물건에 약해 지금은 하나씩 투입', '여러 물체가 붙은 장면 시연 추가'),
       ('하드웨어', '속도와 하중', '소형 팔이라 사람보다 느리고 무겁거나 큰 물품 불가', '대상 품목 한정, 상위 기종 검토'),
       ('데이터', '시연 습관까지 학습', '시작 전 대기 습관이 그대로 학습됨', '녹화 규칙, 대기 자르기 도구화')]
cw = (W - 3 * 0.15) / 4
for i, (k, h, why, todo) in enumerate(lim):
    cx = X0 + i * (cw + 0.15)
    rect(sl, cx, 6.25, cw, 2.3, PANEL)
    chip(sl, cx + 0.18, 6.4, 1.35, k, size=12.5, fill=BP[4], h=0.4)
    text(sl, cx + 1.68, 6.4, cw - 1.8, 0.4, h, size=15.5, bold=True, anchor=MID)
    text(sl, cx + 0.18, 6.97, cw - 0.3, 0.8, why, size=14.5)
    text(sl, cx + 0.18, 7.75, cw - 0.3, 0.75, '대응: ' + todo, size=14.5, bold=True, color=GRN_T)
road = [('단기', '시연 보강', '테이프, 가장자리 칸 시연 추가 후 재측정'),
        ('연동', 'WMS 연동', '작업 기록 API로 창고 시스템 입출고 반영'),
        ('학습', '시뮬레이션 학습', '시뮬레이션 수만 회 학습 후 실물 적용 (실물 강화학습은 1/9로 효과 없음)'),
        ('확산', '여러 대 동시 운영', '품목 추가 도구로 새 물체 인식까지 일원화')]
for i, (k, h, d) in enumerate(road):
    rx = X0 + i * (cw + 0.15)
    rect(sl, rx, 8.7, cw, 1.8, PANEL); rect(sl, rx, 8.7, cw, 0.06, BP[i])
    text(sl, rx + 0.18, 8.78, cw - 0.3, 0.4, f'{k}  |  {h}', size=15, bold=True)
    text(sl, rx + 0.18, 9.22, cw - 0.3, 1.25, d, size=14.5)

# ================================================================ 12. 마무리 (표지 복제)
end = prs.slides.add_slide(LAYOUT)
for ph in list(end.placeholders):
    ph._element.getparent().remove(ph._element)
rid_map = {}
for rId, rel in cover.part.rels.items():
    if 'image' in rel.reltype:
        rid_map[rId] = end.part.relate_to(rel.target_part, rel.reltype)
bg = cover._element.cSld.find(qn('p:bg'))
if bg is not None:
    end._element.cSld.insert(0, copy.deepcopy(bg))
for el in cover.shapes._spTree:
    if el.tag in (qn('p:nvGrpSpPr'), qn('p:grpSpPr')):
        continue
    end.shapes._spTree.append(copy.deepcopy(el))
for node in end._element.iter():
    for attr in (qn('r:embed'), qn('r:link')):
        v = node.get(attr)
        if v in rid_map: node.set(attr, rid_map[v])
END_TXT = {'Text 1': 'ACT 기반 웨어하우스 관리 시스템', 'Text 2': '감사합니다',
           'Text 3': '프로그래밍하는 로봇에서, 보고 배우는 로봇으로',
           'Text 4': '시연 5~10회로 품목 추가  |  작업 구역 기준 집기 91%  |  장비비 35~60만 원',
           'Text 5': '김태익  |  정의찬  |  지동현', 'Text 6': '질의응답'}
for sh in end.shapes:
    if sh.name in END_TXT and sh.has_text_frame:
        set_shape_text(sh, END_TXT[sh.name])
end.notes_slide.notes_text_frame.text = NN(2, 28)
for slide in (cover, end):
    for sh in slide.shapes:
        if sh.has_text_frame:
            for para in sh.text_frame.paragraphs:
                for r in para.runs:
                    r.font.name = FONT
                    rPr = r._r.get_or_add_rPr()
                    for tag in ('a:ea', 'a:cs'):
                        el = rPr.find(qn(tag))
                        if el is None: el = etree.SubElement(rPr, qn(tag))
                        el.set('typeface', FONT)
N_MAIN = page_no[0] + 1   # 본문 + 마무리 장 (= 12)

# ================================================================ 부록 A. 개발 환경 + 시연 수집
sl = new_slide('부록 A. 개발 환경과 데이터 수집', '부록',
               '책상 하나에서 시작해 5주 만에 첫 자율 파지, 시연마다 영상 2개와 관절 값을 저장하고 부족한 위치는 지도로 찾아 보강',
               NN(20, 21))
ph = [('s25_4.jpg', '09/18 리더 팔로 원격 조종'), ('s25_7.jpg', '09/18 캘리브레이션, 관절 범위 기록'),
      ('s25_9.jpg', '10/02 작업 환경 구성'), ('s25_11.jpg', '10/02 YOLO 인식 (물병 0.95, 펜 0.89)'),
      ('s25_13.jpg', '10/16 시연 녹화: 영상 2개 + 관절 값'), ('s25_15.jpg', '10/23 ACT 첫 파지: 스스로 테이프 집음')]
LW = 11.2
pw = (LW - 2 * 0.15) / 3
for i, (im, c_) in enumerate(ph):
    px, py = X0 + (i % 3) * (pw + 0.15), Y0 + (i // 3) * 2.72
    pic(sl, src(im), px, py, pw, 2.3, fit='0C0C0C' if im == 's25_7.jpg' else None)
    cap(sl, px, py + 2.32, pw, c_)
pic(sl, src('s27_8.jpg'), X0, 7.3, 6.0, 2.8, fit='FFFFFF')
cap(sl, X0, 10.12, 6.0, '5종 실패 지도: 빨간 X = 로봇 실패 위치')
pic(sl, src('s27_5.jpg'), X0 + 6.15, 7.3, LW - 6.15, 2.8, fy=1)
cap(sl, X0 + 6.15, 10.12, LW - 6.15, '시연 위치 지도: 칸 숫자 = 시연 수')
RX = X0 + LW + 0.25; RW = XR - RX
iw2 = (RW - 0.15) / 2
pic(sl, src('s26_5.jpg'), RX, Y0, iw2, 2.6)
cap(sl, RX, Y0 + 2.62, iw2, '작업대 카메라: 집는 순간')
pic(sl, src('s26_8.jpg'), RX + iw2 + 0.15, Y0, iw2, 2.6)
cap(sl, RX + iw2 + 0.15, Y0 + 2.62, iw2, '손목 카메라: 같은 순간')
panel(sl, RX, 4.85, RW, 2.3, '시연 방식',
      ['리더 팔을 움직이면 로봇팔이 그대로 추종', '영상 2개 + 관절 값 동시 저장', '규모: 물체 5종 × 100여 회'], size=14)
panel(sl, RX, 7.3, RW, 3.2, '보강 방법',
      ['실패 위치, 시연 부족 칸에 시연 추가', '교정 수집: 실패 직전 상태에서 사람이 이어서 시연',
       '대기 구간 자르기 후 추가 학습', '보강 후 같은 9칸 재측정으로 효과 확인'], size=14)

# ================================================================ 부록 B. 시도한 방법 + 구조 개선
sl = new_slide('부록 B. 시도한 방법과 구조 개선', '부록',
               '시도한 방법 5가지를 비교해 지금 구조(좌표 접근 + ACT 파지)를 도출하고 사무용품 4종에 적용', NN(22, 24))
LW = 11.6
rows = [['시도', '결과', '판단'],
        ['YOLO 좌표로 ACT 출력 보정 (10/30)', '지우개 3/9 → 1/9 하락', '폐기, 좌표는 "다가가기"만 담당'],
        ['kNN 시연 재생 (11/13)', '26/45, 시연과 10px 이내 15/18, 17px 초과 5/12', '비교 기준으로만 사용'],
        ['비스듬한 물체 (11/13)', 'ACT는 펜 방향에 맞춰 손목 회전 3/3', 'kNN은 위치만 사용해 불가, ACT 유지'],
        ['시연을 늘린 v5 (11/13)', '물병 v4 8/9 → v5 7/9, 출발 못 함 반복', '대기 습관 학습, 대기 자르기 (부록 C)'],
        ['평활 0.5 (11/20)', '과한 움직임, 파지 실패 증가', '원래 값 0.3 유지']]
table(sl, X0, Y0, LW, [3.3, 4.3, 4.0], rows, size=14, row_h=0.72, head_h=0.45, align=[L, L, L])
head(sl, X0, 6.0, 8, '물체별 집는 방법 (품목 등록 시 선택)')
meth = [('물병, 부품 3종', '전체 ACT', '카메라만 보고 끝까지 집음'),
        ('지우개, 펜', '접근 + ACT', '좌표로 물체 앞까지 이동 후 파지만 ACT'),
        ('종이, 테이프', '접근 + 좌우 묶기', '접근 뒤 좌우 회전 ±3° 이내로 묶고 ACT 파지')]
for i, (k, h, d) in enumerate(meth):
    ry = 6.45 + i * 1.4
    rect(sl, X0, ry, LW, 1.25, PANEL)
    text(sl, X0 + 0.2, ry, 2.5, 1.25, k, size=14, bold=True, color=SUB, anchor=MID)
    text(sl, X0 + 2.75, ry, 2.7, 1.25, h, size=16, bold=True, anchor=MID)
    text(sl, X0 + 5.5, ry, LW - 5.6, 1.25, d, size=14, anchor=MID)
RX = X0 + LW + 0.25; RW = XR - RX
fl = [('물체 좌표', 'YOLO가 물체 위치 탐지'), ('접근 자세 계산', '비슷한 위치 시연의 관절 값'),
      ('물체 근처로 이동', '계산한 자세로 부드럽게 이동'), ('ACT로 집기', '마지막 파지만 ACT 수행')]
fw = (RW - 0.15) / 2
for i, (h, d) in enumerate(fl):
    fx, fy = RX + (i % 2) * (fw + 0.15), Y0 + (i // 2) * 1.08
    rect(sl, fx, fy, fw, 0.98, TINT if i == 3 else PANEL)
    col = BODY
    text(sl, fx + 0.15, fy + 0.07, fw - 0.25, 0.4, f'{i + 1}. {h}', size=15, bold=True, color=BLUE if i == 3 else BODY)
    text(sl, fx + 0.15, fy + 0.5, fw - 0.25, 0.45, d, size=14.5, color=col)
panel(sl, RX, 3.98, RW, 1.85, '결론',
      ['물체 방향까지 반영한 방법은 ACT뿐이라 유지', '좌표는 "접근"에만 사용, 마지막 파지는 ACT가 담당'], size=14, fill=TINT, accent=True)
rows = [['같은 9칸 성공', '전체 ACT', '접근 방식'], ['펜', '3/9', '**6/9**'], ['테이프', '1/9', '**3/9** (묶기)'], ['종이', '1/9 (11/6)', '**8/9** (묶기)']]
table(sl, RX, 6.45, RW, [2.3, 2.2, 2.4], rows, size=14.5, row_h=0.5, head_h=0.46, align=[C, C, C])
panel(sl, RX, 8.45, RW, 2.05, '안전 장치',
      ['부드러운 출발: 처음 1초 저속 이동', '키 큰 물체부터: 물병, 테이프, 지우개, 펜, 종이 순', '다른 물체 가리기: 집는 물체 외 입력 화면에서 제거'], size=14.5)

# ================================================================ 부록 C. 시연자 대기 습관 + 실행 옵션
sl = new_slide('부록 C. 문제 해결: 대기 습관과 실행 옵션', '부록',
               '시연자 대기 습관을 잘라 출발 문제를 해결하고, 재학습 없이 실행 옵션만 바꿔 부품 성공 70%에서 89%로 향상',
               NN(23, 25))
pic(sl, src('s29_5.png'), X0, Y0, 9.6, 3.84)
cap(sl, X0, Y0 + 3.87, 9.6, 'A 시작 전 1초 넘게 멈춘 시연 비율   B 같은 시작 화면 10개에서 출발 못 한 횟수 (대응 전/후)')
stat(sl, X0 + 9.75, Y0, 3.2, 4.22, '출발 못 한 화면 (10개 중)', '5 → 1~3', ['대기 구간 자르기 후', '모델별 차이'], bsize=32)
RX = X0 + 13.1; RW = XR - RX
for i, (h, b) in enumerate([('증상', '물병 앞에서 출발하지 못하고 제자리 미세 동작 반복'),
                            ('원인', '새 시연의 **55%**가 시작 전 1초 넘게 정지, 시연자 습관이 그대로 학습됨'),
                            ('해결', '대기 구간을 잘라 추가 학습, 품목 추가 도구에 "대기 자르기" 내장')]):
    yy = Y0 + i * 1.44
    rect(sl, RX, yy, RW, 1.34, PANEL)
    text(sl, RX + 0.18, yy + 0.08, 1.0, 0.4, h, size=15, bold=True, color=(RED_T, ORG_T, GRN_T)[i])
    text(sl, RX + 0.18, yy + 0.48, RW - 0.3, 0.84, b, size=14.5)
head(sl, X0, 6.15, 8, '실행 옵션 (재학습 없이 적용)')
rows = [['증상', '원인', '실행 옵션', '효과'],
        ['출발 지연', '책상 너머 배경(사람, 케이블) 변화', '배경 가림', '부품 성공 !!70% → 89%!!'],
        ['시작 자세 어긋남', '시연은 그리퍼를 닫고 시작', '그리퍼 닫고 시작', '출발 안정'],
        ['갑자기 빠른 동작', '동작 묶음 전환 시 목표 튐', '관절 속도 상한', '끄면 위험, 필수'],
        ['동작 중 끊김', '다음 동작 예측(CPU 0.27초) 동안 정지', '다음 동작 미리 계산', '멈춤 {{1E7A3C:7회 → 0회}}'],
        ['동작 전환 시 튐', '새 계획이 실제 팔 위치와 어긋남', '전환 0.33초 섞기', '튐 최대 {{1E7A3C:22° → 11°}}']]
table(sl, X0, 6.58, 13.4, [2.6, 4.6, 2.8, 3.4], rows, size=14.5, row_h=(YB - 6.58 - 0.44) / 5, head_h=0.44, align=[L, L, L, L])
RX = X0 + 13.6; RW = XR - RX
panel(sl, RX, 6.58, RW, 1.89, '설정으로 관리',
      ['품목 묶음별 기본값 + 명령으로 켜고 끔', '같은 모델에 바로 적용, 재학습 불필요'], size=14)
panel(sl, RX, 8.61, RW, 1.89, '교훈',
      ['시연 품질이 곧 모델 품질', '녹화 규칙(바로 출발, 일정한 속도) 문서화'], size=14.5)

# ================================================================ 부록 D. 실물 강화학습 + 현장 문제
sl = new_slide('부록 D. 실물 강화학습과 현장 문제', '부록',
               '테이프 실물 강화학습은 1/9 그대로라 시뮬레이션 학습이 먼저 필요, 현장 문제는 대부분 USB, 전원, 카메라에서 발생',
               NN(26, 27))
LW = 9.3
head(sl, X0, Y0, 8, '실물 강화학습 (테이프)')
rl = [('A. 위치별 보정', ['자리마다 회전, 뻗기 변경', '성공한 쪽으로 보정']),
      ('자동 판정, 리셋', ['들었을 때 쥐면 성공', '성공 시 다른 칸으로']),
      ('B. 성공 재학습', ['성공 27개 + 시연 74개', '기존 모델에 2만 스텝 추가'])]
rw = (LW - 2 * 0.12) / 3
for i, (h, b) in enumerate(rl):
    rx = X0 + i * (rw + 0.12)
    rect(sl, rx, 2.2, rw, 2.75, PANEL)
    text(sl, rx + 0.15, 2.28, rw - 0.25, 0.4, h, size=15, bold=True)
    text(sl, rx + 0.15, 2.75, rw - 0.25, 2.15, b, size=14, bullet=True, space=4)
stat(sl, X0, 5.1, 3.4, 5.4, '결과 (같은 9칸)', '1/9 → 1/9', ['기존 ACT와 A + B 모두 1/9', '테이프는 접근 + 좌우 묶기(3/9)로 결정'], bsize=30, color=RED_T)
panel(sl, X0 + 3.55, 5.1, LW - 3.55, 5.4, '원인 (추정) 및 다음 단계',
      ['실물 하루 약 3시간, **167회**만 시도', '시도의 약 3분의 2가 한 자리에 몰림',
       '같은 열에서도 좌우로 번갈아 빗나감, 위치별 고정 보정으로 해결 불가',
       '다음 단계: 시뮬레이션에서 수만 회 학습 후 실물 적용'], size=14)
RX = X0 + LW + 0.25; RW = XR - RX
head(sl, RX, Y0, 8, '현장 문제와 해결')
rows = [['증상', '원인', '해결'],
        ['캘리브레이션 중단', '관절 4, 5가 중앙을 벗어난 채 시작', '중앙 정렬 후 재보정'],
        ['원격 조종 불가', '6V, 12V 어댑터를 바꿔 꽂음', '어댑터 확인 후 재연결'],
        ['카메라 2대 동시 실행 불가', '같은 USB 허브 대역폭 부족', '카메라를 다른 포트로 분리'],
        ['카메라 번호 바뀜', 'Windows가 번호 재지정', '시작 전 카메라 확인 도구, 열기 재시도'],
        ['대기 후 작업대 카메라 연결 실패', 'USB 절전으로 허브 잠듦', '절전 해제, 허브 연결 정리'],
        ['카메라 위치 변화 시 실패 증가', '시연 때와 화면이 달라짐', '스탠드 고정, 기준 화면과 비교']]
table(sl, RX, 2.2, RW, [3.0, 3.25, 3.35], rows, size=14.5, row_h=(YB - 2.2 - 0.46) / 6, head_h=0.46, align=[L, L, L])

# ---------------------------------------------------------------- 템플릿 예시 장(2~9) 삭제, 쪽 번호
sldIdLst = prs.slides._sldIdLst
for sid in list(sldIdLst)[1:9]:
    prs.part.drop_rel(sid.get(qn('r:id')))
    sldIdLst.remove(sid)
for i, slide in enumerate(prs.slides, 1):
    for sh in slide.shapes:
        if sh.name == 'PageNo':
            sh.text_frame.paragraphs[0].runs[0].text = str(i)
clean_deck(prs)
prs.save(OUT)
print('saved', OUT, len(prs.slides), 'slides')

# ================================================================ 요약본: 부록 뺀 본문 12장
ids = list(sldIdLst)
for el in ids[N_MAIN:]:
    sldIdLst.remove(el)
    prs.part.drop_rel(el.get(qn('r:id')))
for slide in prs.slides:
    for sh in slide.shapes:
        if sh.name == 'Footer':
            r0 = sh.text_frame.paragraphs[0].runs[0]; r0.text = r0.text.replace('PI 발표', 'PI 발표 요약')
prs.save(SUM_OUT)
print('saved', SUM_OUT, len(prs.slides), 'slides')
