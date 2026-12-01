# -*- coding: utf-8 -*-
"""PI 발표 v2 — 회사 기획서 템플릿(PhysicalAI_프로젝트_기획서_템플릿.pptx) 기반 빌드.

실행:  python -X utf8 build.py
결과:  ../ACT 기반 웨어하우스 관리 시스템_v2.pptx
Gemini 이미지(g1~g6)는 ../_assets_v2/ 에 있으면 사용, 없으면 자리표시 상자.
"""
import copy, json, os, re
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
TPL = os.path.join(ROOT, '..', '01_기획', 'PhysicalAI_프로젝트_기획서_템플릿.pptx')
ASSET = os.path.join(ROOT, '_assets_v2')
SRC = os.path.join(ASSET, 'src')
OUT = os.path.join(ROOT, 'ACT 기반 웨어하우스 관리 시스템_v2.pptx')
NOTES = json.load(open(os.path.join(ASSET, 'notes_v1.json'), encoding='utf-8'))

FONT = '맑은 고딕'   # 회사 템플릿 기본 글꼴
BLACK, GRAY_TXT, PANEL, BAR, LINE, HEAD = '000000', '595959', 'F2F2F2', 'E6E6E6', 'A6A6A6', 'D9D9D9'
ACCENT = '000000'  # 템플릿 흑백 톤 유지 (빨강 강조 제거)

prs = Presentation(TPL)
LAYOUT = prs.slides[1].slide_layout
page_no = [1]


# ---------------------------------------------------------------- 기본 도구
def rgb(h): return RGBColor.from_string(h)


def style_run(run, size, bold=False, color=BLACK, italic=False):
    f = run.font
    f.size = Pt(size); f.bold = bold; f.italic = italic; f.name = FONT
    f.color.rgb = rgb(color)
    rPr = run._r.get_or_add_rPr()
    for tag in ('a:ea', 'a:cs'):
        el = rPr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rPr, qn(tag))
        el.set('typeface', FONT)


def add_runs(par, text, size, bold, color, italic=False, hl=ACCENT):
    """'**굵게**', '!!강조색!!' 마크업 지원."""
    for tok in re.split(r'(\*\*.+?\*\*|!!.+?!!)', text):
        if not tok:
            continue
        if tok.startswith('**'):
            style_run(par.add_run(), size, True, color, italic); par.runs[-1].text = tok[2:-2]
        elif tok.startswith('!!'):
            style_run(par.add_run(), size, True, hl, italic); par.runs[-1].text = tok[2:-2]
        else:
            style_run(par.add_run(), size, bold, color, italic); par.runs[-1].text = tok


def set_bullet(par, indent=0.24):
    pPr = par._p.get_or_add_pPr()
    pPr.set('marL', str(Inches(indent))); pPr.set('indent', str(-Inches(indent)))
    bf = etree.SubElement(pPr, qn('a:buFont')); bf.set('typeface', 'Arial')
    bc = etree.SubElement(pPr, qn('a:buChar')); bc.set('char', '•')


def text(sl, x, y, w, h, paras, size=15, bold=False, color=BLACK, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, bullet=False, space=4, italic=False, line=None, margin=0):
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
        b = bullet
        if t.startswith('- '):
            t, b = t[2:], True
        if b: set_bullet(p)
        add_runs(p, t, size, bold, color, italic)
    return tb


def rect(sl, x, y, w, h, fill=PANEL, line=None, shape=MSO_SHAPE.RECTANGLE, dash=False, lw=0.75):
    s = sl.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line); s.line.width = Pt(lw)
        if dash:
            from pptx.enum.dml import MSO_LINE
            s.line.dash_style = MSO_LINE.DASH
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if s.has_text_frame:
        s.text_frame.text = ''
    return s


def panel(sl, x, y, w, h, head, body, size=16, fill=PANEL, head_size=20, gap=0.62):
    rect(sl, x, y, w, h, fill)
    text(sl, x + 0.3, y + 0.2, w - 0.6, 0.45, head, size=head_size, bold=True)
    if body:
        text(sl, x + 0.3, y + 0.2 + gap, w - 0.6, h - gap - 0.3, body, size=size, bullet=True, space=5)


def bar(sl, x, y, w, h, label, body, size=16, label_w=3.0):
    rect(sl, x, y, w, h, BAR)
    text(sl, x + 0.3, y, label_w, h, label, size=20, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, x + 0.3 + label_w, y, w - label_w - 0.6, h, body, size=size, anchor=MSO_ANCHOR.MIDDLE)


def pic(sl, path, x, y, w, h, line=None):
    """비율 유지하며 상자를 채우도록 가운데 기준 자르기."""
    iw, ih = Image.open(path).size
    p = sl.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    tr, ir = w / h, iw / ih
    if ir > tr:
        c = (1 - tr / ir) / 2; p.crop_left = p.crop_right = c
    else:
        c = (1 - ir / tr) / 2; p.crop_top = p.crop_bottom = c
    if line:
        p.line.color.rgb = rgb(line); p.line.width = Pt(0.75)
    return p


def cap_on(sl, x, y, w, h, t):
    """캡션을 사진 아래 일반 글자로 둔다. 사진은 캡션 높이만큼 줄여 전체 틀(x,y,w,h)은 유지."""
    CH = 0.42
    E = lambda v: int(Inches(v))
    for sh in sl.shapes:
        if sh.shape_type == 13 and abs(sh.left - E(x)) < 2000 and abs(sh.top - E(y)) < 2000                 and abs(sh.width - E(w)) < 2000 and abs(sh.height - E(h)) < 2000:
            sh.height = Inches(h - CH)
            iw, ih = sh.image.size
            tr, ir = w / (h - CH), iw / ih
            sh.crop_left = sh.crop_right = sh.crop_top = sh.crop_bottom = 0
            if ir > tr:
                c = (1 - tr / ir) / 2; sh.crop_left = sh.crop_right = c
            else:
                c = (1 - ir / tr) / 2; sh.crop_top = sh.crop_bottom = c
            break
    text(sl, x, y + h - CH + 0.08, w, CH - 0.08, t, size=12, color=GRAY_TXT)


def gem(sl, name, x, y, w, h, cap=None):
    """Gemini 생성 이미지 — 있으면 넣고 없으면 자리표시."""
    for ext in ('png', 'jpg', 'jpeg', 'webp'):
        f = os.path.join(ASSET, f'{name}.{ext}')
        if os.path.exists(f):
            pic(sl, f, x, y, w, h)
            break
    else:
        rect(sl, x, y, w, h, 'FFFFFF', LINE, dash=True)
        text(sl, x, y, w, h, [f'[Gemini 생성 이미지 · {name}]', '_assets_v2/Gemini_이미지_프롬프트.md 참고'],
             size=13, color=GRAY_TXT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, italic=True)
    if cap:
        text(sl, x, y + h + 0.08, w, 0.35, cap, size=12, color=GRAY_TXT)


def src(n): return os.path.join(SRC, n)


def circle_num(sl, x, y, n, d=0.42, fill=BLACK):
    s = rect(sl, x, y, d, d, fill, shape=MSO_SHAPE.OVAL)
    tf = s.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    style_run(p.add_run(), 14, True, 'FFFFFF'); p.runs[0].text = str(n)


def chip(sl, x, y, w, label, fill=BLACK, color='FFFFFF', size=12, h=0.34):
    s = rect(sl, x, y, w, h, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    tf = s.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    style_run(p.add_run(), size, True, color); p.runs[0].text = label


def arrow(sl, x, y, w=0.4, h=0.5, size=22):
    text(sl, x, y, w, h, '→', size=size, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


def _cell_border(cell, color=LINE, w=9525):
    tcPr = cell._tc.get_or_add_tcPr()
    for ch in list(tcPr):
        if ch.tag in (qn('a:lnL'), qn('a:lnR'), qn('a:lnT'), qn('a:lnB'), qn('a:solidFill'), qn('a:noFill')):
            tcPr.remove(ch)
    borders = []
    for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
        ln = etree.Element(qn(tag), w=str(w))
        sf = etree.SubElement(ln, qn('a:solidFill')); etree.SubElement(sf, qn('a:srgbClr'), val=color)
        borders.append(ln)
    for i, ln in enumerate(borders):
        tcPr.insert(i, ln)


def table(sl, x, y, w, colw, rows, size=14, row_h=0.5, head_h=0.5, bold_first_col=True,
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
            cell.margin_left = cell.margin_right = Inches(0.12)
            cell.margin_top = cell.margin_bottom = Inches(0.05)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = (align[c] if align else PP_ALIGN.LEFT) if r else PP_ALIGN.CENTER
            b = r == 0 or (bold_first_col and c == 0) or (last_bold and r == nr - 1)
            add_runs(p, str(rows[r][c]), size, b, BLACK)
            _cell_border(cell)
            fill = HEAD if r == 0 else ('F7F7F7' if (last_bold and r == nr - 1) else 'FFFFFF')
            if fills and (r, c) in fills: fill = fills[(r, c)]
            cell.fill.solid(); cell.fill.fore_color.rgb = rgb(fill)
    return gf


def bar_chart(sl, x, y, w, h, cats, vals, title, fmt='0"%"', colors=None, maxv=100):
    cd = CategoryChartData(); cd.categories = cats; cd.add_series('값', vals)
    gf = sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.has_title = True; ch.chart_title.text_frame.text = title
    tp = ch.chart_title.text_frame.paragraphs[0]
    for r in tp.runs: style_run(r, 14, True)
    ch.has_legend = False
    ch.font.size = Pt(12); ch.font.name = FONT
    va = ch.value_axis; va.maximum_scale = maxv; va.minimum_scale = 0
    va.has_major_gridlines = False; va.visible = False
    ca = ch.category_axis; ca.tick_labels.font.size = Pt(12); ca.format.line.color.rgb = rgb(LINE)
    pl = ch.plots[0]; pl.gap_width = 70; pl.has_data_labels = True
    dl = pl.data_labels; dl.number_format = fmt; dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END; dl.font.size = Pt(14); dl.font.bold = True
    ser = pl.series[0]
    for i, _ in enumerate(cats):
        pt = ser.points[i]; pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb((colors or ['A6A6A6'] * len(cats))[i])
    return gf


# ---------------------------------------------------------------- 슬라이드 틀
def new_slide(title, tag, msg, notes=None):
    sl = prs.slides.add_slide(LAYOUT)
    for ph in list(sl.placeholders):
        ph._element.getparent().remove(ph._element)
    page_no[0] += 1
    text(sl, 0.8, 0.5, 14.0, 0.7, title, size=34, bold=True).name = 'SlideTitle'
    text(sl, 14.6, 0.62, 4.6, 0.5, tag, size=13.5, align=PP_ALIGN.RIGHT).name = 'SecTag'
    ln = sl.shapes.add_connector(1, Inches(0.8), Inches(1.35), Inches(19.2), Inches(1.35))
    ln.line.color.rgb = rgb(BLACK); ln.line.width = Pt(1.5)
    sl.shapes.add_picture(src('logo_footer.png'), Inches(0.8), Inches(10.45), Inches(0.42), Inches(0.4))
    text(sl, 1.35, 10.5, 12.0, 0.3, '2026  FOUNDREAMER 인턴십  ·  PI 발표  ·  ACT 기반 웨어하우스 관리 시스템', size=12).name = 'Footer'
    pn = text(sl, 18.2, 10.5, 1.0, 0.3, str(page_no[0]), size=12, align=PP_ALIGN.RIGHT)
    pn.name = 'PageNo'
    if msg:  # 두괄식 핵심 메시지
        text(sl, 0.8, 1.52, 18.4, 0.45, msg, size=17, bold=True, color='1F1F1F')
    if notes:
        sl.notes_slide.notes_text_frame.text = notes
    return sl


def N(*ids):
    return '\n\n'.join(NOTES.get(str(i), '') for i in ids if NOTES.get(str(i)))


# ================================================================ 1. 표지
cover = prs.slides[0]
COVER_TXT = {
    'Text 1': '부산대학교 AI융합교육원 인턴십  —  Physical AI 프로젝트 (LeRobot SO-101)',
    'Text 2': 'ACT 기반 웨어하우스 관리 시스템',
    'Text 3': '창고 분류 작업용 학습형 로봇팔',
    'Text 4': 'SO-101 로봇팔 · YOLO 물품 인식 · ACT 모방학습 · 웹 관제  |  PI 발표',
    'Text 5': '발표  김태익  ·  팀원  정의찬 · 지동현',
    'Text 6': '발표일  2026. 12. 4.',
    'Text 7': '2026  FOUNDREAMER  인턴십  ·  Physical AI 프로젝트 PI 발표',
}


def set_shape_text(sh, t):
    p = sh.text_frame.paragraphs[0]
    runs = p.runs
    runs[0].text = t
    for r in runs[1:]:
        r._r.getparent().remove(r._r)
    for extra in sh.text_frame.paragraphs[1:]:
        extra._p.getparent().remove(extra._p)


for sh in cover.shapes:
    if sh.name in COVER_TXT and sh.has_text_frame:
        set_shape_text(sh, COVER_TXT[sh.name])
cover.notes_slide.notes_text_frame.text = NOTES.get('1', '')

# ================================================================ 2. 핵심 요약
sl = new_slide('핵심 요약', '10  요약',
               '시연 5~10회로 새 품목을 가르치는 저가 로봇팔 분류 시스템, 정해진 작업 구역 기준 집기 성공률 91%', N(1))
pic(sl, src('h_binA.jpg'), 0.8, 2.2, 5.0, 3.75)
text(sl, 0.8, 6.0, 5.0, 0.35, '실제 운영 화면 · 부품을 수거함으로 이송 중', size=12, color=GRAY_TXT)
stats = [('91%', '작업 구역 기준 집기 성공', '30/33 · 사무용품 가운데 열 + 부품 투입 구역'),
         ('8종', '처리 품목', '사무용품 5종 + 공장 부품 3종'),
         ('5~10회', '새 품목당 시연', '공장 부품 종류당 시연 5개 → 8/9'),
         ('35~60만 원', '필수 장비비', '로봇팔 키트 + USB 카메라 2대')]
for i, (big, lab, sub) in enumerate(stats):
    cx, cy = 6.1 + (i % 2) * 6.7, 2.2 + (i // 2) * 1.95
    rect(sl, cx, cy, 6.4, 1.8, PANEL)
    text(sl, cx + 0.3, cy + 0.15, 5.9, 0.7, big, size=32, bold=True, color=ACCENT)
    text(sl, cx + 0.3, cy + 0.92, 5.9, 0.35, lab, size=16, bold=True)
    text(sl, cx + 0.3, cy + 1.32, 5.9, 0.35, sub, size=12.5, color=GRAY_TXT)
cols = [('문제', ['창고 피킹은 수작업 의존, 피킹 비용은 운영비의 최대 55%',
                  '규칙 기반 로봇은 품목이 바뀌면 재프로그래밍 필요']),
        ('해결', ['YOLO 인식 → 작업 규칙 → ACT 모방학습 집기',
                  '사람 시연(리더 팔)으로 동작 학습, 코드 수정 불필요']),
        ('성과', ['9칸 전체 39% → 67% (접근 + ACT 구조 도입)',
                  '공장 부품 3종 추가 · 웹 관제 · 비상정지 구현'])]
for i, (h, b) in enumerate(cols):
    panel(sl, 0.8 + i * 6.25, 6.5, 5.9, 2.3, h, b, size=16)
bar(sl, 0.8, 9.0, 18.4, 1.1, '결론',
    '품목이 바뀌어도 **현장 작업자가 시연으로 가르치는 로봇** → 다품종 소량 현장도 자동화 가능', size=17)

# ================================================================ 3. 문제
sl = new_slide('문제 (Problem)', '01  문제',
               '품목이 바뀔 때마다 재프로그래밍이 필요해 다품종 소량 창고의 피킹은 아직 수작업', N(2))
gem(sl, 'g1_problem', 0.8, 2.2, 7.6, 6.65)
cap_on(sl, 0.8, 2.2, 7.6, 6.65, '생성 이미지 · 혼합 물품을 손으로 분류하는 피킹 작업')
panel(sl, 8.8, 2.2, 10.4, 2.15, '현황 및 문제점',
      ['입고 분류와 피킹이 창고 작업의 큰 비중, 대부분 사람이 직접 수행',
       '피킹 비용은 창고 운영비의 **최대** !!55%!!¹'])
panel(sl, 8.8, 4.55, 10.4, 2.15, '기존 자동화의 한계',
      ['규칙 기반 로봇: 품목마다 잡는 위치 · 동작을 사람이 프로그래밍',
       '품목 변경 시 재프로그래밍 · 재시험 → 소량 다품종 현장 도입 곤란'])
panel(sl, 8.8, 6.9, 10.4, 1.95, '왜 학습형 로봇(Physical AI)인가',
      ['사람 시연만으로 동작 학습 → 품목 · 위치 변화 대응',
       '저가 로봇팔(SO-101, 약 30~55만 원)로 중소 현장 도입 가능'])
bar(sl, 0.8, 9.05, 18.4, 0.95, '문제 한 줄 요약',
    '품목이 자주 바뀌는 현장에는 **프로그래밍 없이 가르칠 수 있는 로봇**이 필요함', size=17)
text(sl, 0.8, 10.05, 18.4, 0.3,
     '¹ de Koster, Le-Duc, Roodbergen (2007), Design and control of warehouse order picking: A literature review, EJOR 182(2)',
     size=10, color=GRAY_TXT)

# ================================================================ 4. 해결
sl = new_slide('해결 (Solution)', '02  해결',
               '사람이 집어 보이면 로봇이 배우는 구조: 보기(YOLO), 판단(작업 규칙), 집기(ACT)', N(3))
rect(sl, 0.8, 2.2, 18.4, 1.35, PANEL)
text(sl, 1.1, 2.35, 3.2, 0.45, '핵심 아이디어', size=20, bold=True)
text(sl, 1.1, 2.88, 17.8, 0.6,
     '리더 팔 텔레오퍼레이션으로 사람이 몇십 번 집어 보이면 → ACT 정책이 카메라 영상만 보고 관절 동작을 직접 생성 → 스스로 반복',
     size=15)
rect(sl, 0.8, 3.75, 18.4, 4.0, PANEL)
text(sl, 1.1, 3.9, 6.0, 0.45, '학습 파이프라인', size=20, bold=True)
text(sl, 9.0, 3.95, 9.9, 0.4, '수집 → 학습 → 추론 → 평가 · 보강 반복', size=13, color=GRAY_TXT, align=PP_ALIGN.RIGHT)
steps = [('s25_9.jpg', '① 환경 구성', '캘리브레이션 · 카메라 2대 고정'),
         ('s25_11.jpg', '② 인식 데이터', '사진 250장 라벨링 · YOLO 학습'),
         ('s25_13.jpg', '③ 시연 수집', '물체 5종 × 100여 회 녹화'),
         ('s25_15.jpg', '④ ACT 학습 · 추론', 'GPU 서버 학습 · CPU 실행'),
         ('s27_8.jpg', '⑤ 평가 · 보강', '9칸 평가 → 실패 위치 시연 추가')]
bw = 3.2
for i, (im, h, d) in enumerate(steps):
    bx = 1.1 + i * (bw + 0.38)
    rect(sl, bx, 4.5, bw, 3.05, 'FFFFFF', LINE)
    pic(sl, src(im), bx + 0.1, 4.6, bw - 0.2, 1.95)
    text(sl, bx + 0.15, 6.62, bw - 0.3, 0.4, h, size=16, bold=True)
    text(sl, bx + 0.15, 7.05, bw - 0.3, 0.45, d, size=13.5)
    if i < 4: arrow(sl, bx + bw, 5.7, 0.38, 0.5)
panel(sl, 0.8, 7.95, 9.05, 2.2, 'AI 적용 포인트',
      ['YOLO: 카메라 영상 → 물품 종류 · 위치',
       'ACT: 카메라 2대 + 관절 상태 → 관절 동작 직접 생성',
       '좌표 접근 + ACT 파지 결합 → 위치 변화 대응'], size=15)
panel(sl, 10.15, 7.95, 9.05, 2.2, '차별점 · 관측 설정',
      ['관측: 작업대(head) · 손목(wrist) 카메라 2대 + 관절 6축',
       '행동: 관절 목표값 6축',
       '품목별 방법: 전체 ACT / 접근 + ACT / 접근 + 좌우 묶기'], size=15)

# ================================================================ 5. 시스템 구성
sl = new_slide('제품 구성 (System)', '03  제품 구성',
               '카메라 2대와 노트북 한 대로 동작하고, 시작과 정지는 웹 관제 화면에서 처리', N(4))
rect(sl, 0.8, 2.2, 11.6, 5.75, 'FFFFFF', LINE)
text(sl, 1.05, 2.32, 6, 0.4, '시스템 구성도', size=16, bold=True)
flow = [('s04_23.jpg', '카메라 2대', '작업대 · 손목 시점'), ('s04_24.jpg', 'YOLO 인식', '물품 종류 · 위치'),
        ('s04_25.jpg', '작업 선택', '순서 · 분류함 · 재시도'), ('s04_26.jpg', 'ACT 정책', '시연으로 배운 집기'),
        ('s04_27.jpg', '로봇팔', '분류함으로 이송')]
fw = 1.95
for i, (im, h, d) in enumerate(flow):
    fx = 1.05 + i * (fw + 0.3)
    pic(sl, src(im), fx, 2.9, fw, 1.5, line=LINE)
    rect(sl, fx, 4.5, fw, 1.05, 'F2F2F2' if i != 3 else 'E6E6E6')
    text(sl, fx, 4.56, fw, 0.4, h, size=14, bold=True, align=PP_ALIGN.CENTER)
    text(sl, fx, 4.98, fw, 0.5, d, size=11.5, align=PP_ALIGN.CENTER)
    if i < 4: arrow(sl, fx + fw - 0.02, 4.75, 0.34, 0.5, 18)
text(sl, 1.05, 5.68, 11.1, 0.4, '↕  상태 · 명령', size=13, color=GRAY_TXT, align=PP_ALIGN.CENTER)
rect(sl, 1.05, 6.15, 11.1, 1.55, BLACK)
pic(sl, src('s11_5.png'), 1.2, 6.27, 2.3, 1.3)
text(sl, 3.75, 6.25, 8.2, 0.45, '웹 관제 (노트북 · 휴대폰)', size=16, bold=True, color='FFFFFF')
text(sl, 3.75, 6.72, 8.2, 0.9, '시작 · 일시정지 · 중지 · 비상정지 · 설정 · 작업 기록 확인 / WMS 연동 API (예정)',
     size=13, color='FFFFFF')
tags = [('H/W', 'SO-101 리더 · 팔로워, USB 카메라 2대, 노트북'),
        ('S/W 수집', 'LeRobot 원격 조종, 녹화 도구, 품목 추가 도구'),
        ('데이터셋', 'YOLO 사진 250장+, 시연 5종 × 100여 회'),
        ('모델', 'YOLO, 물체별 ACT, 이어 학습 약 1.5시간'),
        ('S/W 추론', '작업 선택(키 큰 순서) · 배경 덮기 · 백그라운드 예측'),
        ('모니터링', '웹 대시보드, 작업 기록, 9칸 평가 화면')]
for i, (k, v) in enumerate(tags):
    ty = 2.2 + i * 0.97
    rect(sl, 12.7, ty, 6.5, 0.85, PANEL)
    chip(sl, 12.85, ty + 0.25, 1.35, k, fill='FFFFFF', color=BLACK, size=12)
    text(sl, 14.35, ty, 4.7, 0.85, v, size=12.5, anchor=MSO_ANCHOR.MIDDLE)
panel(sl, 0.8, 8.15, 9.05, 2.0, '데이터 수집 · 보강 방식',
      ['9칸 시연 위치 지도로 부족 칸 확인 → 시연 보강',
       '실패 위치에 교정 시연 추가(DAgger) · 대기 구간 자르기',
       '보강 후 같은 9칸 재측정으로 효과 확인'], size=15)
panel(sl, 10.15, 8.15, 9.05, 2.0, '안전 · 제약',
      ['비상정지: 그 자세로 즉시 정지 · 관절 속도 상한 · 처음 1초 저속 출발',
       '키 큰 물체부터 집어 충돌 방지 · 무겁거나 큰 물품 제외',
       '반복 실패 물품은 사람에게 넘김'], size=15)

# ================================================================ 6. 주요 기능
sl = new_slide('주요 기능 (로봇 동작 단위)', '02  해결',
               '인식부터 비상정지까지 7개 동작 구현 완료, WMS 연동만 다음 단계로 남음', N(10))
rows = [['No.', '동작 · 기능', '설명', '관측 → 행동', '현재 결과', '상태'],
        ['1', '물품 인식', '작업대 물품 종류 · 위치 탐지', '작업대 카메라 → 바운딩박스', '8종 인식 (물병 0.95 · 펜 0.89)', '완료'],
        ['2', '작업 선택', '집을 순서 · 분류함 결정', '인식 결과 → 대상 물품', '물병→테이프→지우개→펜→종이', '완료'],
        ['3', '접근', '물체 앞까지 이동', 'YOLO 좌표 → 접근 자세', '펜 3/9 → 6/9 · 종이 1/9 → 8/9', '완료'],
        ['4', '파지', 'ACT 정책으로 집어 들기', '카메라 2대 + 관절 → 관절 6축', '정해진 작업 구역 30/33 (91%)', '완료'],
        ['5', '이송 · 투입', '해당 분류함으로 이동 · 놓기', '관절 상태 → 관절 6축', '부품 3종 부품별 수거함 분류', '완료'],
        ['6', '실패 재시도', '놓치면 재시도, 반복 실패 시 사람에게 전달', '파지 결과 → 재시도 · 알림', '대시보드 주의 알림', '완료'],
        ['7', '비상정지', '누르면 그 자세로 즉시 정지', '웹 버튼 → 정지', '시연 영상 2', '완료'],
        ['8', 'WMS 연동', '처리 기록을 창고 시스템으로 전송', 'API', '—', '예정']]
C = PP_ALIGN.CENTER; L = PP_ALIGN.LEFT
table(sl, 0.8, 2.2, 18.4, [0.6, 1.7, 4.0, 3.6, 3.9, 0.9], rows, size=13.5, row_h=0.52,
      align=[C, L, L, L, L, C], fills={(8, 5): BAR})
frames = [('h_pick.jpg', '① 인식 · 집기 (짧은 부품 93%)'), ('h_binA.jpg', '② 부품 A 수거함 이송'),
          ('h_binC.jpg', '③ 긴 부품 C 수거함 투입'), ('h_estop.jpg', '④ 비상정지 · 그 자세로 정지')]
for i, (im, cap) in enumerate(frames):
    fx = 0.8 + i * 4.65
    pic(sl, src(im), fx, 7.1, 4.4, 2.75, line=LINE)
    text(sl, fx, 9.9, 4.4, 0.35, cap, size=13, bold=True)

# ================================================================ 7. 유스케이스
sl = new_slide('유스케이스 (적용 현장)', '04  활용',
               '작은 물품을 종류별로 나누는 작업이면 창고 · 공장 · 사무실 어디든 같은 구조로 적용', N(5, 6, 7, 8, 9))
ucs = [('s06_4.png', '혼합 부품 분류', '실증', ['나사 · 너트 · 브래킷 혼합 박스 입고', '종류 인식 → 종류별 수거함 이송', '무인 분류, 못 집은 부품만 알림'], '계단형 부품 3종 18/18'),
       ('s07_4.png', '사무 · 연구실 정리', '실증', ['테이프 · 펜 · 지우개 · 물병 산재', '웹에서 시작 → 키 큰 물품부터 수거', '무인 정리, 결과 웹 표시'], '프로토타입 실물 시연 가능'),
       ('s08_4.png', '조립 부품 키팅', '확장', ['제품마다 부품 조합 상이', '작업 지시대로 필요한 부품만 키트 투입', '작업자는 조립만 수행'], '필요: 작은 부품 파지 · 수량 세기 · 작업 지시 연동'),
       ('s09_4.png', '반품 재분류', '확장', ['혼합 반품 상자 적재', '하나씩 꺼내 인식 → 카테고리별 바구니', '재입고 준비, 처리 수 기록'], '필요: 손상 판별 · 품목 확대 · WMS 연동')]
for i, (im, h, st, b, now) in enumerate(ucs):
    ux = 0.8 + i * 4.65
    pic(sl, src(im), ux, 2.2, 4.45, 3.7)
    chip(sl, ux + 0.15, 2.35, 1.0, '실증 완료' if st == '실증' else '확장 과제',
         fill=BLACK if st == '실증' else 'FFFFFF', color='FFFFFF' if st == '실증' else BLACK, size=11)
    rect(sl, ux, 6.0, 4.45, 4.15, PANEL)
    text(sl, ux + 0.25, 6.12, 4.0, 0.45, f'{i + 1}. {h}', size=19, bold=True)
    for j, (lab, t) in enumerate(zip(['상황', '로봇', '결과'], b)):
        text(sl, ux + 0.25, 6.7 + j * 0.72, 0.7, 0.4, lab, size=13, bold=True, color=GRAY_TXT)
        text(sl, ux + 0.95, 6.7 + j * 0.72, 3.35, 0.7, t, size=14)
    rect(sl, ux + 0.2, 9.0, 4.05, 0.95, 'FFFFFF')
    text(sl, ux + 0.35, 9.0, 3.8, 0.95, now, size=13, bold=True, anchor=MSO_ANCHOR.MIDDLE)
text(sl, 0.8, 10.17, 18.4, 0.28, '현장 이미지 = 생성 이미지(활용 예시), 하단 칸 = 현재 결과 또는 추가 필요 사항', size=11, color=GRAY_TXT)

# ================================================================ 8. 웹 관제
sl = new_slide('활용 시나리오 · 웹 관제', '04  활용',
               '카메라, 작업 기록, 상태, 비상정지를 노트북 · 휴대폰 한 화면에 배치', N(10, 11))
DX, DY, DW = 0.8, 2.2, 10.8
DH = DW * 1536 / 2732
pic(sl, src('s11_5.png'), DX, DY, DW, DH, line=LINE)
marks = [(0.30, 0.10), (0.30, 0.60), (0.935, 0.095), (0.935, 0.425), (0.935, 0.835)]
for n, (fx, fy) in enumerate(marks, 1):
    circle_num(sl, DX + fx * DW, DY + fy * DH, n, 0.48, ACCENT)
desc = [('카메라 2대 실시간', '작업대 · 손목 시점, YOLO 인식 결과 표시'),
        ('작업 기록', '시작 · 완료 · 실패 · 재시도 이력, 주의와 오류 필터'),
        ('상태 · 숫자', '정리 완료 · 직접 정리 필요 · 남은 물건 수'),
        ('조작', '정리 시작 · 일시정지(집던 물품까지) · 계속 · 중지(처음 자세)'),
        ('비상정지', '누르는 즉시 그 자세로 정지, 확인 후 재시작')]
for i, (h, d) in enumerate(desc):
    yy = 2.2 + i * (DH + 0.12) / 5
    rect(sl, 11.9, yy, 7.3, (DH + 0.12) / 5 - 0.12, PANEL)
    circle_num(sl, 12.1, yy + 0.3, i + 1, 0.46, ACCENT)
    text(sl, 12.75, yy + 0.1, 6.3, 0.4, h, size=16, bold=True)
    text(sl, 12.75, yy + 0.52, 6.3, 0.55, d, size=13.5)
text(sl, 0.8, 8.67, 6, 0.4, '운영자의 하루', size=18, bold=True)
day = [('품목 등록', '품목 추가 도구로 시연 녹화 · 학습'), ('작업 시작', '휴대폰 · 웹에서 분류 규칙 선택'),
       ('자동 분류', '키 큰 물품부터, 실패 시 재시도'), ('예외 처리', '못 집은 물품 알림, 위험 시 비상정지'),
       ('기록', '처리 수 · 실패 기록 (WMS는 연동 후)')]
for i, (h, d) in enumerate(day):
    dx = 0.8 + i * 3.73
    rect(sl, dx, 9.12, 3.4, 1.05, BAR)
    text(sl, dx + 0.18, 9.17, 3.1, 0.4, f'0{i + 1}  {h}', size=14, bold=True)
    text(sl, dx + 0.18, 9.57, 3.1, 0.55, d, size=12)
    if i < 4: arrow(sl, dx + 3.38, 9.4, 0.35, 0.5, 16)

# ================================================================ 9. 확장성
sl = new_slide('확장성 · 새 품목 추가', '04  활용',
               '사진 라벨링과 시연 5~10회면 새 품목 추가, 공장 부품 3종으로 8/9 ~ 9/9 확인', N(12, 13))
TX, TY, TW, TH = 0.8, 2.2, 8.0, 7.95
THI = TH - 0.42                               # 캡션 자리 뺀 사진 높이
CC = (1 - (TW / THI) / (1480 / 1260)) / 2     # 좌우 자르기 비율
pic(sl, src('s13_5.jpg'), TX, TY, TW, THI, line=LINE)
for n, (fx, fy) in enumerate([((0.13 - CC) / (1 - 2 * CC), 0.12), ((0.12 - CC) / (1 - 2 * CC), 0.47), ((0.82 - CC) / (1 - 2 * CC), 0.30)], 1):
    circle_num(sl, TX + fx * TW, TY + fy * THI, n, 0.46, ACCENT)
cap_on(sl, TX, TY, TW, TH, '품목 추가 도구 · 9칸 평가 (펜 6/9)  ① 4단계 탭  ② 칸별 결과 즉시 표시  ③ 평가 시작')
stg = [('1단계 · 항상', '사진 라벨링으로 인식 추가', ['새 품목 사진 라벨링 → YOLO 추가 학습', '부품: 종류당 45장']),
       ('2단계 · 필요 시', '시연으로 집기 추가', ['기존 정책에서 이어 학습', '부품: 종류당 시연 5개로 8/9']),
       ('3단계', '설정에서 등록', ['분류함 · 집는 순서 · 집는 방법', '(전체 ACT 또는 접근 + ACT) 지정'])]
for i, (k, h, b) in enumerate(stg):
    sx = 9.1 + i * 3.4
    rect(sl, sx, 2.2, 3.25, 2.55, PANEL)
    text(sl, sx + 0.2, 2.3, 2.9, 0.35, k, size=12, bold=True, color=GRAY_TXT)
    text(sl, sx + 0.2, 2.65, 2.95, 0.45, h, size=15.5, bold=True)
    text(sl, sx + 0.2, 3.25, 2.95, 1.45, b, size=13.5, bullet=True)
rect(sl, 9.1, 4.95, 10.1, 1.5, PANEL)
text(sl, 9.3, 5.03, 8, 0.4, '품목 추가 도구 4단계 (화면 하나로 안내)', size=16, bold=True)
tool = [('준비', '카메라 번호 · 구도 확인'), ('시연 녹화', '부족한 칸 보고 녹화'), ('학습', '대기 자르기 · 이어 학습'), ('평가', '9칸 시험, 결과 즉시 표시')]
for i, (h, d) in enumerate(tool):
    tx = 9.3 + i * 2.48
    text(sl, tx, 5.5, 2.35, 0.4, f'{i + 1}  {h}', size=14.5, bold=True)
    text(sl, tx, 5.9, 2.35, 0.5, d, size=12.5)
bar_chart(sl, 9.1, 6.65, 6.0, 3.5, ['시연 5개', '시연 10개', '시연 15개'], [8 / 9 * 100, 100, 8 / 9 * 100],
          '종류당 시연 수별 성공률 (부품 3종 · 9회)', fmt='0"%"', colors=['7F7F7F', BLACK, '7F7F7F'], maxv=120)
rect(sl, 15.35, 6.65, 3.85, 3.5, BAR)
text(sl, 15.6, 6.8, 3.4, 0.4, '검증 결과', size=17, bold=True)
text(sl, 15.6, 7.35, 3.45, 2.7, ['5 · 10 · 15개 → 8/9 · 9/9 · 8/9', '투입 구역 안 기준', '**시연 5개로도 8/9**'],
     size=14.5, bullet=True)

# ================================================================ 10. 성과
sl = new_slide('성과 (Outcome)', '05  성과',
               '정해진 작업 구역 기준 집기 성공률 91% (30/33), 작업대 전체 9칸 기준은 67%', N(14))
rect(sl, 0.8, 2.2, 5.2, 3.6, PANEL)
text(sl, 1.1, 2.35, 4.8, 1.3, '91%', size=66, bold=True, color=ACCENT)
text(sl, 1.1, 3.75, 4.6, 0.45, '작업 구역 기준 집기 성공률', size=17, bold=True)
text(sl, 1.1, 4.25, 4.6, 1.4, ['30/33 시도', '사무용품 가운데 열 12/15', '부품 투입 구역 18/18'], size=13, bullet=True)
rows = [['구분', '지표', '결과', '측정 방법'],
        ['정량', '정해진 작업 구역 기준 성공률', '**91%** (30/33)', '사무용품 가운데 열 + 부품 투입 구역'],
        ['정량', '작업대 전체 9칸 성공률', '**67%** (30/45)', '사무용품 5종 × 9칸, 11/27 측정'],
        ['정량', '1개 집어 드는 시간', '약 **11초** (7~16초)', '11/27 성공 39회 중앙값'],
        ['범위', '처리 품목', '**8종**', '사무용품 5 + 공장 부품 3'],
        ['일반화', '새 품목 추가', '시연 5개 → **8/9**', '공장 부품 3종, 종류당']]
table(sl, 6.3, 2.2, 12.9, [1.1, 3.0, 2.6, 4.6], rows, size=13.5, row_h=0.6, align=[C, L, L, L])
text(sl, 0.8, 6.1, 9, 0.4, '물체별 결과 · 가운데 열 3칸', size=17, bold=True)
objs = [('물병', 3), ('지우개', 2), ('테이프', 1), ('펜', 3), ('종이', 3)]
for i, (nm, k) in enumerate(objs):
    gx = 0.85 + i * 1.95
    for r in range(3):
        for c in range(3):
            fill = 'FFFFFF'
            if c == 1: fill = BLACK if (2 - r) < k else 'D9D9D9'
            rect(sl, gx + c * 0.58, 6.7 + r * 0.58, 0.52, 0.52, fill, LINE if c != 1 else None)
    text(sl, gx - 0.1, 8.5, 1.9, 0.4, f'{nm} {k}/3', size=15, bold=True, align=PP_ALIGN.CENTER)
text(sl, 0.8, 9.1, 9.2, 1.1, ['검정 = 성공 · 회색 = 실패 · 흰 칸 = 측정 외', '테이프 최저(1/3) → 한계 · 향후 과제 참고'],
     size=12.5, color=GRAY_TXT, bullet=True)
bar_chart(sl, 10.3, 6.1, 8.9, 4.05, ['ACT 기준 (11/6)', '시연 재생 kNN (11/13)', '최종 모델 (11/27)'], [39, 58, 67],
          '같은 9칸 성공률 추이 (사무용품 5종)', colors=['BFBFBF', '7F7F7F', ACCENT], maxv=90)

# ================================================================ 11. 위치별 측정
sl = new_slide('성과 · 위치별 집기 (같은 9칸)', '05  성과',
               '좌표 접근 도입 후 같은 9칸 성공률 39% → 67%, 남은 실패는 시연이 없는 가장자리에 몰림', N(15))
rows = [['물체', 'ACT 기준 (11/6)', '시연 재생 kNN (11/13)', '최종 모델 (11/27)', '집는 방법'],
        ['물병', '8/12', '6/9', '**7/9**', '전체 ACT'],
        ['지우개', '6/12', '5/9', '**6/9**', '접근 + ACT'],
        ['테이프', '2/9', '2/9', '**3/9**', '접근 + 좌우 묶기'],
        ['펜', '3/9', '6/9', '**6/9**', '접근 + ACT'],
        ['종이', '1/9', '7/9', '**8/9**', '접근 + 좌우 묶기'],
        ['합계', '20/51 (39%)', '26/45 (58%)', '**30/45 (67%)**', '']]
table(sl, 0.8, 2.2, 9.6, [1.3, 2.0, 2.4, 2.2, 2.3], rows, size=14.5, row_h=0.6167, align=[C, C, C, C, L], last_bold=True)
panel(sl, 0.8, 6.65, 9.6, 3.5, '해석',
      ['좌표 접근(접근 + ACT): 펜 3/9 → 6/9, 종이 1/9 → 8/9',
       'kNN 시연 재생: 시연과 10px 이내 15/18, 17px 초과 5/12 → 시연 사이 위치 보간 불가',
       '실패는 시연이 없는 가장자리에 몰림 → 시연 보강으로 개선 여지',
       '테이프 3/9로 가장 낮음 → 한계 · 향후 과제'], size=15.5)
pic(sl, src('s27_8.jpg'), 10.8, 2.2, 8.4, 4.2, line=LINE)
pic(sl, src('s27_5.jpg'), 10.8, 6.65, 4.1, 3.5, line=LINE)
text(sl, 15.1, 6.65, 4.1, 3.5, ['위: 5종 실패 지도', '빨간 X = 로봇 실패 위치', '아래: 시연 위치 지도', '칸 숫자 = 시연 수, 붉은 칸 = 부족', '→ 실패 · 부족 칸부터 시연 추가'],
     size=14, bullet=True)

# ================================================================ 12. 시연 영상
def movie(sl, vid, poster, x, y, w, crop):
    l, t, r, b = crop
    vh = w * (1080 * (1 - t - b)) / (1920 * (1 - l - r))
    mv = sl.shapes.add_movie(src(vid), Inches(x), Inches(y), Inches(w), Inches(vh),
                             poster_frame_image=src(poster), mime_type='video/mp4')
    mv.crop_left, mv.crop_top, mv.crop_right, mv.crop_bottom = l, t, r, b
    return vh

sl = new_slide('시연 1 · 부품 분류', '05  성과',
               '부품을 하나씩 투입하면 종류를 인식해 각 수거함으로 이송 (실제 운영 화면, 2배속)', N(19, 20))
vh = movie(sl, 's20_video.mp4', 'p_s20.png', 0.8, 2.2, 18.4, (0.035, 0.23, 0.035, 0.25))
sc = [('0:04', '짧은 부품 인식 · 집기'), ('0:10', '부품 A 수거함 이송'), ('0:16', '중간 부품 인식 · 집기'),
      ('0:20', '부품 B 수거함 이송'), ('0:26', '긴 부품 인식 · 집기'), ('0:34', '부품 C 수거함 이송 → 복귀')]
ty = 2.2 + vh + 0.2
rect(sl, 0.8, ty, 18.4, 10.15 - ty, PANEL)
rh = (10.15 - ty - 0.2) / 2
for j, (t, d) in enumerate(sc):
    cx, cy = 1.1 + (j % 3) * 6.1, ty + 0.1 + (j // 3) * rh
    text(sl, cx, cy, 0.9, rh, t, size=16, bold=True, color=ACCENT, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, cx + 0.95, cy, 5.0, rh, d, size=16, anchor=MSO_ANCHOR.MIDDLE)

sl = new_slide('시연 2 · 비상정지', '05  성과',
               '집는 도중 비상정지를 누르면 그 자세로 즉시 멈추고, 확인을 거쳐 처음 자세로 복귀', N(21))
vh = movie(sl, 's21_video.mp4', 'p_s21.png', 0.8, 2.2, 13.6, (0.035, 0.148, 0.035, 0.0))
sc = [('0:00', '종이 집기 시작'), ('0:04', '비상정지 버튼 누름'), ('0:06', '그 자세로 즉시 정지'),
      ('0:08', '"물건을 놓을까요?" 확인'), ('0:14', '"다시 정리할까요?" 확인'), ('0:16', '처음 자세로 복귀')]
rh = (vh + 0.1) / 6
for j, (t, d) in enumerate(sc):
    cy = 2.2 + j * rh
    rect(sl, 14.7, cy, 4.5, rh - 0.1, PANEL)
    text(sl, 14.9, cy, 0.85, rh - 0.1, t, size=16, bold=True, color=ACCENT, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, 15.8, cy, 3.35, rh - 0.1, d, size=14.5, anchor=MSO_ANCHOR.MIDDLE)
bar(sl, 0.8, 2.2 + vh + 0.2, 18.4, 10.15 - (2.2 + vh + 0.2), '안전 정지 3단계',
    '일시정지(지금 집던 물품까지) · 중지(바로 처음 자세로) · 비상정지(그 자세로 즉시)', size=16, label_w=3.0)

# ================================================================ 13. 도입 사양
sl = new_slide('도입 사양 · 비용', '06  도입',
               '로봇팔 키트와 카메라 2대, 장비비 약 35~60만 원으로 시작 가능 (설치 · 인력 제외)', N(16))
rows = [['구분', '항목', '내역', '수량', '금액'],
        ['H/W', '로봇팔 키트', 'SO-101 리더 + 팔로워', '1세트', '약 30~55만 원 ($220~400)'],
        ['H/W', 'USB 카메라', '작업대 · 손목 시점', '2대', '약 5만 원'],
        ['선택', '노트북', '실행용, GPU 없이 CPU', '1대', '보유 장비 활용'],
        ['선택', 'GPU 서버', '학습용', '—', '클라우드 GPU 대체 가능'],
        ['합계', '필수 장비', '', '', '**약 35~60만 원**']]
table(sl, 0.8, 2.2, 11.6, [1.0, 1.7, 3.0, 1.0, 3.6], rows, size=14, row_h=0.62, align=[C, L, L, C, L], last_bold=True)
pic(sl, src('s25_9.jpg'), 0.8, 5.95, 5.6, 4.2)
cap_on(sl, 0.8, 5.95, 5.6, 4.2, '실제 작업 환경 · 로봇팔, 카메라, 노트북')
rect(sl, 6.7, 5.95, 5.7, 4.2, PANEL)
text(sl, 7.0, 6.1, 5.2, 0.45, '처리 속도', size=20, bold=True)
text(sl, 7.0, 6.65, 5.2, 1.1, '약 11초', size=48, bold=True, color=ACCENT)
text(sl, 7.0, 7.85, 5.2, 0.4, '1개 집어 드는 시간', size=16, bold=True)
text(sl, 7.0, 8.35, 5.25, 1.7, ['11/27 성공 39회 중앙값 (7~16초)', '수거함 이동까지 포함한 시간은 측정 예정'], size=14, bullet=True)
rect(sl, 12.7, 2.2, 6.5, 2.0, BLACK)
text(sl, 13.0, 2.3, 6.0, 0.95, '35~60만 원', size=40, bold=True, color='FFFFFF')
text(sl, 13.0, 3.25, 6.0, 0.85, ['필수 장비 합계 · 로봇팔 키트 + 카메라 2대', '장비비 기준 · 설치 · 학습 인력 제외 (프로토타입)'], size=13, color='FFFFFF', space=2)
text(sl, 12.7, 4.45, 6.5, 0.4, '새 품목 투입까지', size=18, bold=True)
add = [('1 · 인식', '사진 라벨링 → YOLO 추가 (부품 종류당 45장)'), ('2 · 시연', '리더 팔로 5~10번 집어 보임 (1번 약 20초)'),
       ('3 · 학습', '기존 정책에서 이어 학습, GPU 약 1.5시간'), ('4 · 투입', '웹 설정에서 분류함 · 순서 지정 후 운영')]
for i, (h, d) in enumerate(add):
    yy = 4.95 + i * 1.3
    rect(sl, 12.7, yy, 6.5, 1.15, PANEL)
    text(sl, 12.95, yy + 0.1, 6.0, 0.4, h, size=15, bold=True)
    text(sl, 12.95, yy + 0.52, 6.0, 0.55, d, size=13)

# ================================================================ 14. 차별성
sl = new_slide('차별성 · 규칙 기반 피킹 로봇과 비교', '06  도입',
               '속도와 정밀도는 규칙 기반 로봇이 앞서고, 품목이 자주 바뀌는 중소 현장은 본 시스템이 유리', N(17))
c1 = 18.4 * 3.5 / 18.1; c2 = 18.4 * 7.3 / 18.1
gem(sl, 'g2_rulerobot', 0.8 + c1, 2.2, c2, 2.55)
pic(sl, src('h_cmp.jpg'), 0.8 + c1 + c2, 2.2, c2, 2.55)
rect(sl, 0.8, 2.2, c1, 2.55, PANEL)
text(sl, 1.0, 2.2, c1 - 0.3, 2.55, ['**작업 방식 비교**', '좌: 티칭 펜던트 프로그래밍', '(생성 이미지)', '우: 본 시스템 운영 화면'],
     size=13, anchor=MSO_ANCHOR.MIDDLE, space=8)
rows = [['항목', '규칙 기반 피킹 로봇', '본 시스템 (ACT 모방학습)'],
        ['대상 현장', '대형 물류센터 · 고정 품목 라인', '품목이 자주 바뀌는 중소 현장'],
        ['도입 구성', '셀 구축 · 시스템 연동 포함', '로봇팔 키트 + 카메라 2대, 필수 장비 35~60만 원'],
        ['새 품목 추가', '잡는 위치 · 경로 재프로그래밍', '사진 라벨링 + 필요 시 종류당 시연 5~10개'],
        ['동작 만들기', '엔지니어가 경로 설계', '사람 시연에서 학습, 어려운 품목만 접근 방식 지정'],
        ['강점', '빠름 · 정확함', '품목 변화에 빠른 대응, 저비용'],
        ['약점', '품목 변경마다 비용 발생', '속도 · 정밀도 낮음, 작업 범위 좁음']]
table(sl, 0.8, 4.9, 18.4, [3.5, 7.3, 7.3], rows, size=15, row_h=0.56, fills={(0, 2): 'BFBFBF'})
pts = [('자동화', '엔지니어 없이 품목 추가', '코드 수정 대신 현장 작업자가 시연 · 라벨링'),
       ('확장성', '같은 구조로 새 현장', '사무용품 → 공장 부품, 인식 · 판단 · 집기 구조 재사용'),
       ('운영', '설정만 바꿔 재배치', '품목 · 순서 · 분류함 웹 변경, 못 집은 물품은 사람에게')]
for i, (k, h, d) in enumerate(pts):
    px = 0.8 + i * 6.25
    rect(sl, px, 8.95, 5.9, 1.2, PANEL)
    chip(sl, px + 0.25, 9.08, 1.1, k, size=12)
    text(sl, px + 1.5, 9.08 - 0.08, 4.3, 0.5, h, size=16.5, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, px + 0.25, 9.55, 5.45, 0.5, d, size=14)

# ================================================================ 15. 기대효과
sl = new_slide('기대효과', '07  기대효과',
               '엔지니어 없이 현장 작업자가 품목을 추가하고, 작업 기록으로 다음 보강 위치 파악', None)
cards = [('g3_teach', '현장 작업자가 직접 가르침', ['코드 수정 대신 시연 5~10회 · 사진 라벨링', '시연 녹화 + 이어 학습 약 1.5시간']),
         ('g4_sort', '다품종 소량 현장 자동화', ['필수 장비 35~60만 원', '사무용품 → 공장 부품, 같은 구조 재사용']),
         ('g5_dashboard', '웹 관제 · 작업 기록 활용', ['노트북 · 휴대폰에서 시작 · 정지', '처리 수 · 실패 기록 → 데이터 보강 근거'])]
for i, (g, h, b) in enumerate(cards):
    cx = 0.8 + i * 6.25
    gem(sl, g, cx, 2.2, 5.9, 3.3)
    rect(sl, cx, 5.5, 5.9, 2.0, PANEL)
    text(sl, cx + 0.3, 5.62, 5.4, 0.45, h, size=18, bold=True)
    text(sl, cx + 0.3, 6.15, 5.4, 1.3, b, size=14, bullet=True)
panel(sl, 0.8, 7.75, 9.05, 2.4, '현장 체감',
      ['반복 분류 자동화 → 작업자는 품목 등록 · 예외 처리에 집중',
       '못 집은 물품만 사람에게 전달 · 위험하면 비상정지',
       '품목이 바뀌면 시연 녹화와 이어 학습 약 1.5시간으로 대응'], size=15)
rect(sl, 10.15, 7.75, 9.05, 2.4, PANEL)
gem(sl, 'g6_scale', 10.35, 7.95, 3.0, 2.0)
text(sl, 13.6, 7.92, 5.4, 0.45, '확산 방향', size=20, bold=True)
text(sl, 13.6, 8.5, 5.45, 1.6, ['WMS 연동 → 입출고 기록 자동 반영', '키팅 · 반품 재분류로 작업 확장', '여러 대 동시 운영'],
     size=14, bullet=True)

# ================================================================ 16. 한계 · 과제
sl = new_slide('한계 · 향후 과제', '08  과제',
               '테이프(3/9)처럼 약한 품목과 장면 변화가 남은 과제, 시연 보강과 시뮬레이션 학습으로 대응 예정', N(18))
lim = [('물체별 편차', 's27_8.jpg', '불안정한 품목 존재', '테이프는 접근 방식으로도 3/9, 실패는 주로 가장자리', '가장자리 시연 보강, 시뮬레이션 학습'),
       ('환경', 's25_11.jpg', '장면 변화에 민감', '붙어 있는 부품 · 낯선 물건에 약해 지금은 하나씩 투입', '여러 물체가 붙은 장면 시연 추가'),
       ('하드웨어', 's25_9.jpg', '속도 · 하중', '소형 팔이라 사람보다 느리고 무겁거나 큰 물품 불가', '대상 품목 한정, 상위 기종 검토'),
       ('데이터', 's26_5.jpg', '시연 습관까지 학습', '시작 전 대기 습관이 그대로 학습됨', '녹화 규칙 · 대기 자르기 도구화')]
for i, (k, im, h, why, todo) in enumerate(lim):
    cx = 0.8 + i * 4.7
    pic(sl, src(im), cx, 2.2, 4.4, 1.55)
    chip(sl, cx + 0.12, 2.32, 1.25, k, size=11.5)
    rect(sl, cx, 3.75, 4.4, 2.15, PANEL)
    text(sl, cx + 0.2, 3.85, 4.0, 0.45, h, size=16.5, bold=True)
    text(sl, cx + 0.2, 4.32, 4.05, 0.85, why, size=13)
    text(sl, cx + 0.2, 5.2, 4.05, 0.6, '→ ' + todo, size=13, bold=True)
text(sl, 0.8, 6.08, 8, 0.4, '향후 과제 로드맵', size=18, bold=True)
road = [('단기', '시연 보강', '테이프 · 가장자리 칸 시연 추가, 재측정'),
        ('연동', 'WMS 연동', '작업 기록 API → 창고 시스템 입출고 반영'),
        ('학습', 'sim-to-real', '시뮬레이션 수만 회 학습 후 실물 이전'),
        ('확산', '여러 대 동시 운영', '품목 추가 도구로 새 물체 인식까지 일원화')]
for i, (k, h, d) in enumerate(road):
    rx = 0.8 + i * 4.7
    rect(sl, rx, 6.55, 4.3, 1.95, PANEL)
    chip(sl, rx + 0.25, 6.75, 0.9, k, size=12)
    text(sl, rx + 1.3, 6.75 - 0.08, 2.9, 0.5, h, size=17, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, rx + 0.25, 7.3, 3.85, 1.1, d, size=15)
    if i < 3: arrow(sl, rx + 4.3, 7.25, 0.4, 0.5)
bar(sl, 0.8, 8.75, 18.4, 1.35, '강화학습 시도',
    '테이프 실물 강화학습 1/9 → 1/9로 개선 없음. 실물 3시간 · 167회로는 부족해 시뮬레이션 선행 필요 (부록 G)', size=15, label_w=3.2)

# ================================================================ 17. 일정
sl = new_slide('추진 경과 (10주)', '09  일정',
               '추석 연휴 주를 뺀 10주 동안 작업일 9번, 설계부터 최종 측정까지 4단계로 진행', N(23, 24))
import datetime as _dt
D0 = _dt.date(2026, 9, 14)                      # 첫 주 월요일
GX, GW, NW = 3.6, 15.6, 12                      # 간트 영역
def gx(m, d): return GX + (_dt.date(2026, m, d) - D0).days / 7 * (GW / NW)
text(sl, 0.8, 2.2, 2.6, 0.45, '단계', size=14, bold=True, anchor=MSO_ANCHOR.MIDDLE)
for w in range(NW):
    wd = D0 + _dt.timedelta(days=7 * w)
    x = GX + w * GW / NW
    rect(sl, x, 2.2, GW / NW - 0.03, 0.45, HEAD)
    text(sl, x, 2.2, GW / NW, 0.45, f'{wd.month}/{wd.day}', size=12, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if w:
        ln = sl.shapes.add_connector(1, Inches(x), Inches(2.75), Inches(x), Inches(8.05))
        ln.line.color.rgb = rgb('D9D9D9'); ln.line.width = Pt(0.75)
hx = GX + 1 * GW / NW                           # 9/21 주 = 추석 연휴
rect(sl, hx, 2.75, GW / NW - 0.03, 5.3, 'F7F7F7')
text(sl, hx, 7.55, GW / NW, 0.4, '추석 연휴', size=11, color=GRAY_TXT, align=PP_ALIGN.CENTER)
phases = [('1 · 설계', (9, 18), (10, 9), 'D9D9D9', BLACK, ['09/18 구동 · 캘리브레이션', '10/02 인식 데이터 250장 · YOLO']),
          ('2 · 프로토타입', (10, 16), (11, 6), 'BFBFBF', BLACK, ['10/16 녹화 도구 · 시연 수집', '10/23 첫 자율 파지', '10/30 GPU 재학습 · 웹 관제']),
          ('3 · 평가 · 확장', (11, 6), (11, 27), '7F7F7F', 'FFFFFF', ['11/06 9칸 평가 · 시연 보강', '11/13 좌표 접근 + ACT', '11/20 실행 옵션 · 물체별 방법']),
          ('4 · 마무리', (11, 27), (12, 6), BLACK, 'FFFFFF', ['11/27 최종 측정', '12/04 최종 발표'])]
for i, (lab, a, b, fill, col, items) in enumerate(phases):
    y = 2.85 + i * 1.3
    rect(sl, 0.8, y, 2.6, 1.15, PANEL)
    text(sl, 1.0, y, 2.4, 1.15, lab, size=15, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    x1, x2 = gx(*a), gx(*b)
    rect(sl, x1, y, x2 - x1 - 0.05, 1.15, fill)
    text(sl, x1 + 0.15, y + 0.06, x2 - x1 - 0.25, 1.05, items, size=12, color=col, anchor=MSO_ANCHOR.MIDDLE, space=1)
mil = [('10/23', '첫 자율 파지', '시연 학습만으로 테이프를 집어 수거함까지 이동'),
       ('11/13', '구조 변경', 'YOLO 좌표로 다가가고 마지막 파지만 ACT'),
       ('11/20', '실행 옵션', '재학습 없이 부품 성공 70% → 89%'),
       ('11/27', '최종 측정', '같은 9칸 30/45, 작업 구역 30/33')]
for i, (d, h, t) in enumerate(mil):
    mx = 0.8 + i * 4.7
    rect(sl, mx, 8.35, 4.4, 1.8, PANEL)
    text(sl, mx + 0.25, 8.45, 1.6, 0.6, d, size=24, bold=True, color=ACCENT)
    text(sl, mx + 1.85, 8.55, 2.45, 0.45, h, size=16, bold=True)
    text(sl, mx + 0.25, 9.15, 4.0, 0.9, t, size=13.5)

# ================================================================ 부록 · 참고: 사람 작업과의 비교 (감사 장 바로 뒤, 부록 맨 앞)
sl = new_slide('참고 · 사람 작업과의 비교', '부록',
               '한 번의 정리는 사람이 빠르고, 매일 반복되는 분류 시간에서 로봇의 효과가 나는 구조',
               '사람이 하는 편이 빠르지 않느냐고 물으시면: 한 번 정리만 보면 맞습니다. 지금은 1개 집는 데 약 11초라 사람이 빠릅니다. '
               '다만 하루 1시간짜리 반복 분류도 근무일 약 250일이면 1년에 약 250시간입니다(가정치). 로봇은 그 반복을 맡고 사람은 못 집은 물품만 처리합니다. '
               '속도는 다음 단계에서 시간당 처리 개수를 사람과 같은 조건으로 측정해 비교하겠습니다. 수거함 이동까지 포함한 시간은 아직 측정하지 않았습니다.\n\n'
               '기존 제품과의 차이를 물으시면 차별성 장(13장)의 대상 현장 · 도입 구성 행으로 돌아가 설명합니다.')
rect(sl, 0.8, 2.2, 6.05, 3.2, 'FFFFFF', LINE)
text(sl, 1.1, 2.35, 5.4, 0.4, '1회 정리 기준', size=14, bold=True, color=GRAY_TXT)
text(sl, 1.1, 2.85, 5.4, 1.1, '약 11초 / 개', size=40, bold=True)
text(sl, 1.1, 4.35, 5.5, 0.8, ['현재 속도는 사람이 더 빠름', '11/27 성공 39회 중앙값'], size=14)
rect(sl, 7.15, 2.2, 6.05, 3.2, BLACK)
text(sl, 7.45, 2.35, 5.5, 0.4, '매일 반복 기준', size=14, bold=True, color='FFFFFF')
text(sl, 7.45, 2.85, 5.5, 1.1, '연 약 250시간', size=40, bold=True, color='FFFFFF')
text(sl, 7.45, 4.35, 5.5, 0.8, ['하루 1시간 × 근무일 약 250일', '(가정치, 현장 물량 확인 필요)'], size=14, color='FFFFFF')
pic(sl, src('s11_5.png'), 13.5, 2.2, 5.7, 5.7 * 1536 / 2732, line=LINE)
text(sl, 13.5, 5.45, 5.7, 0.35, '웹 관제: 못 집은 물품은 "직접 정리 필요"로 집계', size=12, color=GRAY_TXT)
roles = [('로봇', '반복 분류', ['정해진 순서대로 집어 분류함에 이송', '놓치면 재시도, 작업 기록 저장']),
         ('사람', '예외 처리', ['못 집은 물품만 직접 정리', '새 품목은 시연 5~10회로 추가']),
         ('남은 확인', '정량 비교', ['수거함 이동까지 포함한 사이클 시간', '같은 조건의 사람 작업 시간'])]
for i, (k, h, b) in enumerate(roles):
    rx = 0.8 + i * 6.25
    rect(sl, rx, 5.8, 5.9, 2.25, PANEL)
    chip(sl, rx + 0.25, 5.98, 1.25, k, size=12)
    text(sl, rx + 1.65, 5.98 - 0.08, 4.0, 0.5, h, size=17, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, rx + 0.25, 6.55, 5.45, 1.4, b, size=15, bullet=True, space=4)
bar(sl, 0.8, 8.3, 18.4, 1.85, '다음 측정',
    ['같은 물품 · 같은 조건에서 사람과 로봇의 시간당 처리 개수 비교', '수거함 이동까지 포함한 사이클 시간 측정'], size=17, label_w=2.6)

# ================================================================ 부록
sl = new_slide('부록 A · 개발 환경과 첫 파지', '부록', '책상 하나에서 시작해 5주 만인 10/23에 첫 자율 파지 성공', N(22, 25))
ph = [('s25_4.jpg', '09/18 텔레오퍼레이션 · 리더 팔로 조종'), ('s25_7.jpg', '09/18 캘리브레이션 · 관절 범위 기록'),
      ('s25_9.jpg', '10/02 작업 환경 · 로봇팔, 카메라, 노트북'), ('s25_11.jpg', '10/02 YOLO 인식 · 물병 0.95, 펜 0.89'),
      ('s25_13.jpg', '10/16 시연 녹화 · 영상 2개 + 관절 값'), ('s25_15.jpg', '10/23 ACT 첫 파지 · 스스로 테이프 집음')]
for i, (im, cap) in enumerate(ph):
    px, py = 0.8 + (i % 3) * 6.25, 2.2 + (i // 3) * 4.05
    pic(sl, src(im), px, py, 5.9, 3.45, line=LINE)
    text(sl, px, py + 3.5, 5.9, 0.4, cap, size=13.5, bold=True)

sl = new_slide('부록 B · 시연 수집 · 데이터 보강', '부록', '시연마다 영상 2개와 관절 값을 저장하고, 비거나 실패한 위치는 지도로 찾아 보강', N(26, 27))
for i, (im, cap) in enumerate([('s26_5.jpg', '작업대 카메라 · 테이프를 집는 순간'), ('s26_8.jpg', '손목 카메라 · 같은 순간'),
                               ('s27_5.jpg', '시연 위치 지도 · 칸 숫자 = 시연 수')]):
    px = 0.8 + i * 4.55
    pic(sl, src(im), px, 2.2, 4.3, 3.65, line=LINE)
    cap_on(sl, px, 2.2, 4.3, 3.65, cap)
panel(sl, 14.45, 2.2, 4.75, 3.65, '시연 방식',
      ['리더 팔을 움직이면 로봇팔이 그대로 추종', '영상 2개 + 관절 값 동시 저장', '규모: 물체 5종 × 100여 회'], size=15)
pic(sl, src('s27_8.jpg'), 0.8, 6.05, 8.2, 4.1, line=LINE)
panel(sl, 9.3, 6.05, 9.9, 4.1, '보강 방법',
      ['5종 실패 지도: 빨간 X = 로봇 실패 위치', '실패 위치 · 시연 부족 칸에 시연 추가', '교정 수집: 실패 직전 상태에서 사람이 이어서 시연',
       '보강 후 같은 9칸 재측정으로 효과 확인'], size=16)

sl = new_slide('부록 C · 시도한 방법 비교', '부록', '써 본 방법 5가지를 비교해 지금 구조(좌표 접근 + ACT 파지)를 도출', N(28))
rows = [['시도', '결과', '판단'],
        ['YOLO 좌표로 ACT 출력 보정 (10/30)', '지우개 3/9 → 1/9 하락', '폐기. 좌표는 "다가가기"만 담당 (부록 E)'],
        ['kNN 시연 재생 (11/13)', '26/45. 시연과 10px 이내 15/18, 17px 초과 5/12', '비교 기준으로만 사용. 시연 사이 위치 보간 불가'],
        ['비스듬한 물체 (11/13)', 'ACT는 펜 방향에 맞춰 손목 회전 3/3', 'kNN은 위치만 사용해 불가 → ACT 유지'],
        ['시연을 늘린 v5 (11/13)', '물병 v4 8/9 → v5 7/9, 출발 못 함 반복', '시연자 대기 습관 학습 → 대기 자르기 (부록 D)'],
        ['평활 0.5 (11/20)', '과한 움직임, 파지 실패 증가', '원래 값 0.3 유지']]
table(sl, 0.8, 2.2, 18.4, [4.6, 6.4, 7.4], rows, size=15, row_h=1.05)
bar(sl, 0.8, 8.25, 18.4, 1.85, '결론',
    ['물체 방향까지 반영한 방법은 ACT뿐 → 유지', '좌표는 "접근"에만 사용, 마지막 파지는 ACT가 담당'], size=16)

sl = new_slide('부록 D · 문제 해결: 시연자 대기 습관', '부록', '새 시연의 55%가 시작 전 1초 이상 멈춰 있었고, 대기 구간을 잘라 출발 문제 해결', N(29))
pic(sl, src('s29_5.png'), 0.8, 2.2, 12.4, 4.96, line=LINE)
text(sl, 0.8, 7.22, 12.4, 0.4, 'A 시작 전 1초 넘게 멈춘 시연 비율 · B 같은 시작 화면 10개에서 출발 못 한 횟수 (대응 전 → 후)', size=12, color=GRAY_TXT)
for i, (h, b) in enumerate([('증상', ['물병 앞에서 움찔거리기만 하고 출발하지 않음']),
                            ('원인', ['새 시연의 **55%**가 시작 전 1초 넘게 정지', '시연자 습관이 그대로 학습됨']),
                            ('해결', ['대기 구간을 잘라 재학습 → 바로 출발', '품목 추가 도구에 "대기 자르기" 내장'])]):
    panel(sl, 13.5, 2.2 + i * 1.705, 5.7, 1.555, h, b, size=14.5, head_size=18, gap=0.55)
rect(sl, 0.8, 7.75, 6.0, 2.4, BLACK)
text(sl, 1.1, 7.88, 5.5, 0.4, '결과 · 출발 못 한 화면 (10개 중)', size=15, bold=True, color='FFFFFF')
text(sl, 1.1, 8.3, 5.5, 1.0, '5 → 1~3', size=48, bold=True, color='FFFFFF')
text(sl, 1.1, 9.45, 5.5, 0.55, '대기 구간 자르기 후 · 모델별 차이', size=14, color='FFFFFF')
rect(sl, 7.1, 7.75, 12.1, 2.4, BAR)
text(sl, 7.4, 7.88, 5, 0.45, '교훈', size=20, bold=True)
text(sl, 7.4, 8.45, 11.6, 1.6, ['시연 품질이 곧 정책 품질, 시연자 습관까지 그대로 학습', '녹화 규칙(바로 출발 · 일정한 속도) 문서화',
                                '대기 시연 비율 10/30 16% → 11/6 55%로 늘어난 시점에 문제 발생'], size=15.5, bullet=True)

sl = new_slide('부록 E · 구조 개선: 좌표 접근 + ACT 파지', '부록', '멀리는 YOLO 좌표로, 가까이는 ACT로 집는 방식을 사무용품 4종에 적용', N(30, 32))
fl = [('물체 좌표', 'YOLO가 물체 위치 탐지'), ('접근 자세 계산', '비슷한 위치 시연의 관절 값'),
      ('물체 근처로 이동', '계산한 자세로 부드럽게 이동'), ('ACT로 집기', '마지막 파지만 ACT 수행')]
for i, (h, d) in enumerate(fl):
    fx = 0.8 + i * 4.7
    rect(sl, fx, 2.2, 4.3, 1.45, BLACK if i == 3 else PANEL)
    col = 'FFFFFF' if i == 3 else BLACK
    text(sl, fx + 0.25, 2.32, 3.9, 0.45, f'{i + 1}  {h}', size=17, bold=True, color=col)
    text(sl, fx + 0.25, 2.85, 3.9, 0.7, d, size=13.5, color=col)
    if i < 3: arrow(sl, fx + 4.3, 2.65, 0.4, 0.5)
meth = [('물병 · 부품 3종', '전체 ACT', '카메라만 보고 끝까지 집음'),
        ('지우개 · 펜', '접근 + ACT', '좌표로 물체 앞까지 이동 후 파지만 ACT'),
        ('종이 · 테이프', '접근 + 좌우 묶기', '접근 뒤 좌우 회전 ±3° 이내로 묶고 ACT 파지')]
text(sl, 0.8, 3.95, 9, 0.4, '물체별 집는 방법 (품목 등록 시 선택)', size=18, bold=True)
for i, (k, h, d) in enumerate(meth):
    ry = 4.5 + i * 1.22
    rect(sl, 0.8, ry, 10.6, 1.16, PANEL)
    text(sl, 1.05, ry, 2.6, 1.16, k, size=14, bold=True, color=GRAY_TXT, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, 3.7, ry, 2.6, 1.16, h, size=17, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, 6.3, ry, 5.0, 1.16, d, size=14, anchor=MSO_ANCHOR.MIDDLE)
rows = [['같은 9칸 성공', '전체 ACT', '접근 방식'], ['펜', '3/9', '**6/9**'], ['테이프', '1/9', '**3/9** · 묶기'], ['종이', '1/9 (11/6)', '**8/9** · 묶기']]
table(sl, 11.8, 3.95, 7.4, [2.4, 2.4, 2.6], rows, size=16, row_h=1.19, head_h=0.55, align=[C, C, C])
text(sl, 0.8, 8.38, 9, 0.4, '안전 장치', size=18, bold=True)
for i, (h, d) in enumerate([('부드러운 출발', '처음 1초 저속 이동'), ('키 큰 물체부터', '물병 → 테이프 → 지우개 → 펜 → 종이'),
                            ('다른 물체 가리기', '집는 물체 외 입력 화면에서 제거')]):
    rect(sl, 0.8 + i * 6.25, 8.88, 5.9, 1.27, PANEL)
    text(sl, 1.05 + i * 6.25, 8.98, 5.5, 0.45, h, size=16.5, bold=True)
    text(sl, 1.05 + i * 6.25, 9.48, 5.5, 0.6, d, size=14)

sl = new_slide('부록 F · 실행 옵션', '부록', '재학습 없이 실행 옵션만 바꿔 부품 성공 70% → 89%, 멈춤 7회 → 0회', N(31))
rows = [['증상', '원인', '실행 옵션', '효과'],
        ['출발 못 하고 꿈틀', '책상 너머 배경(사람 · 케이블) 변화', '배경 덮기', '부품 성공 **70% → 89%**'],
        ['시작 자세 어긋남', '시연은 그리퍼를 닫고 시작', '그리퍼 닫고 시작', '출발 안정'],
        ['갑자기 빠른 동작', '동작 묶음 전환 시 목표 튐', '관절 속도 상한', '끄면 위험, 필수'],
        ['멈칫멈칫', '다음 동작 예측(CPU 0.27초) 동안 정지', '백그라운드 예측', '멈춤 **7회 → 0회**'],
        ['전환 때 움찔', '새 계획이 실제 팔 위치와 어긋남', '전환 0.33초 섞기', '튐 최대 **22° → 11°**']]
table(sl, 0.8, 2.2, 18.4, [3.3, 6.0, 3.6, 5.5], rows, size=15.5, row_h=1.05)
bar(sl, 0.8, 8.3, 18.4, 1.8, '설정으로 관리', ['품목 묶음별 기본값 + 명령으로 켜고 끔', '같은 모델에 바로 적용, 재학습 불필요'], size=16)

sl = new_slide('부록 G · 실물 강화학습 (테이프)', '부록', '테이프에 실물 강화학습을 적용했으나 1/9 그대로, 시뮬레이션 학습이 먼저 필요', N(33))
for i, (k, h, b) in enumerate([('A · 위치별 보정', '시도하며 보정값 학습', ['자리마다 좌우 회전 · 뻗기를 조금씩 변경', '성공한 쪽으로 보정 이동']),
                               ('자동 판정 · 리셋', '사람 없이 반복', ['한 번 더 들어 올려 그리퍼가 쥐고 책상 자리가 비면 성공', '성공 시 다른 칸에 놓고 다음 시도']),
                               ('B · 성공 재학습', '잘된 시도로 이어 학습', ['성공 시도 27개 + 시연 74개', '기존 모델에서 2만 스텝 이어 학습'])]):
    px = 0.8 + i * 6.25
    rect(sl, px, 2.2, 5.9, 2.45, PANEL)
    text(sl, px + 0.3, 2.35, 5.3, 0.35, k, size=13, bold=True, color=GRAY_TXT)
    text(sl, px + 0.3, 2.75, 5.3, 0.45, h, size=18, bold=True)
    text(sl, px + 0.3, 3.35, 5.35, 1.8, b, size=15.5, bullet=True)
    if i < 2: arrow(sl, px + 5.9, 3.2, 0.35, 0.5)
rect(sl, 0.8, 4.9, 6.6, 5.25, BLACK)
text(sl, 1.1, 5.15, 6, 0.4, '결과 · 같은 9칸', size=15, bold=True, color='FFFFFF')
text(sl, 1.1, 5.9, 6, 1.5, '1/9 → 1/9', size=60, bold=True, color='FFFFFF')
text(sl, 1.1, 7.9, 6, 2.0, ['기존 ACT와 A + B 모두 1/9', '테이프는 접근 + 좌우 묶기(3/9)로 결정'], size=16, color='FFFFFF', bullet=True)
panel(sl, 7.7, 4.9, 11.5, 5.25, '원인 (추정) · 다음 단계',
      ['실물 하루 약 3시간, **167회**만 시도, 그마저 한 자리에 집중', '데이터 부족 · 짧은 학습 시간',
       '시도의 약 3분의 2가 먼 줄 로봇 왼쪽 한 자리에 몰림',
       '같은 열에서도 좌우로 번갈아 빗나감 → 위치별 고정 보정으로 해결 불가',
       '다음 단계: 시뮬레이션에서 수만 회 학습 후 실물 이전(sim-to-real)'], size=17)

sl = new_slide('부록 H · 현장 문제와 해결', '부록', '현장 문제는 대부분 USB · 전원 · 카메라에서 발생, 확인 도구와 고정으로 해결', N(34))
rows = [['증상', '원인', '해결'],
        ['캘리브레이션 중단', '관절 4 · 5가 중앙에서 벗어난 채 시작', '관절 값 읽어 중앙 정렬 후 재보정'],
        ['원격 조종 갑자기 안 됨', '리더 6V · 팔로워 12V 어댑터 바꿔 꽂음', '어댑터 확인 후 재연결'],
        ['카메라 2대 동시에 안 켜짐', '같은 USB 허브 대역폭 부족', '카메라를 다른 포트로 분리'],
        ['카메라 번호 바뀜', '재연결 시 Windows가 순서 재지정', '시작 전 카메라 확인 도구, 열기 재시도'],
        ['쉬고 나면 작업대 카메라 안 열림', 'USB 절전으로 허브 잠듦', '절전 해제, 리더 팔을 같은 허브에 연결'],
        ['카메라 조금만 움직여도 실패 증가', '시연 때와 화면이 달라짐', '스탠드 나사 · 테이프 고정, 기준 화면 비교']]
table(sl, 0.8, 2.2, 18.4, [5.0, 6.7, 6.7], rows, size=16, row_h=1.18)

# ================================================================ 마무리 (표지 복제)
end = prs.slides.add_slide(LAYOUT)
for ph in list(end.placeholders):
    ph._element.getparent().remove(ph._element)
src_slide = prs.slides[0]
rid_map = {}
for rId, rel in src_slide.part.rels.items():
    if 'image' in rel.reltype:
        rid_map[rId] = end.part.relate_to(rel.target_part, rel.reltype)
bg = src_slide._element.cSld.find(qn('p:bg'))
if bg is not None:
    end._element.cSld.insert(0, copy.deepcopy(bg))
for el in src_slide.shapes._spTree:
    if el.tag in (qn('p:nvGrpSpPr'), qn('p:grpSpPr')):
        continue
    end.shapes._spTree.append(copy.deepcopy(el))
for node in end._element.iter():
    for attr in (qn('r:embed'), qn('r:link')):
        v = node.get(attr)
        if v in rid_map: node.set(attr, rid_map[v])
END_TXT = {'Text 1': 'ACT 기반 웨어하우스 관리 시스템', 'Text 2': '감사합니다',
           'Text 3': '프로그래밍하는 로봇에서, 보고 배우는 로봇으로',
           'Text 4': '시연 5~10회로 품목 추가 · 작업 구역 기준 집기 91% · 장비비 35~60만 원',
           'Text 5': '김태익  ·  정의찬  ·  지동현', 'Text 6': '질의응답'}
for sh in end.shapes:
    if sh.name in END_TXT and sh.has_text_frame:
        set_shape_text(sh, END_TXT[sh.name])
end.notes_slide.notes_text_frame.text = NOTES.get('35', '')

# ---------------------------------------------------------------- 특수기호 정리 (사람이 쓰는 문장부호로)
SYM_FIX = [  # (원문 일부, 바꿀 글) 화살표 문장은 조사로 풀기
    ('생성 이미지 · ', '생성 이미지: '), ('실제 운영 화면 · ', '실제 운영 화면: '), ('품목 · 위치 변화', '품목/위치 변화'),
    ('품목 추가 도구 · ', '품목 추가 도구: '), ('물체별 결과 · 가운데 열 3칸', '물체별 결과 (가운데 열 3칸)'),
    ('실제 작업 환경 · 로봇팔, 카메라, 노트북', '실제 작업 환경 (로봇팔, 카메라, 노트북)'),
    ('작업대 카메라 · ', '작업대 카메라: '), ('손목 카메라 · ', '손목 카메라: '),
    ('결과 · 출발 못 한 화면', '결과: 출발 못 한 화면'),
    ('자동 판정 · 리셋', '자동 판정 및 리셋'), ('결과 · 같은 9칸', '결과 (같은 9칸)'), ('원인 (추정) · 다음 단계', '원인 (추정) 및 다음 단계'),
    ('물병→테이프→지우개→펜→종이', '물병, 테이프, 지우개, 펜, 종이 순'),
    ('물병 → 테이프 → 지우개 → 펜 → 종이', '물병, 테이프, 지우개, 펜, 종이 순'),
    ('시연 5개 → 8/9', '시연 5개로 8/9'), ('시연 5개 → ', '시연 5개로 '),
    ('YOLO 인식 → 작업 규칙 → ACT 모방학습 집기', 'YOLO 인식, 작업 규칙, ACT 모방학습 집기'),
    (' → 다품종 소량 현장도', '으로 다품종 소량 현장도'),
    ('재시험 → 소량 다품종', '재시험으로 소량 다품종'),
    ('동작 학습 → 품목', '동작 학습, 품목'),
    ('집어 보이면 → ', '집어 보이면 '), ('직접 생성 → 스스로 반복', '직접 생성하고 스스로 반복'),
    ('수집 → 학습 → 추론 → 평가 · 보강 반복', '수집, 학습, 추론, 평가/보강 반복'),
    ('9칸 평가 → 실패 위치', '9칸 평가 후 실패 위치'),
    ('카메라 영상 → 물품 종류 · 위치', '카메라 영상으로 물품 종류, 위치 파악'),
    ('관절 상태 → 관절 동작 직접 생성', '관절 상태로 관절 동작 직접 생성'),
    ('결합 → 위치 변화 대응', '결합으로 위치 변화 대응'),
    ('부족 칸 확인 → 시연 보강', '부족 칸 확인 후 시연 보강'),
    ('관측 → 행동', '입력 / 출력'),
    ('작업대 카메라 → ', '작업대 카메라 / '), ('인식 결과 → ', '인식 결과 / '), ('YOLO 좌표 → ', 'YOLO 좌표 / '),
    ('카메라 2대 + 관절 → ', '카메라 2대 + 관절 / '), ('관절 상태 → 관절 6축', '관절 상태 / 관절 6축'),
    ('파지 결과 → ', '파지 결과 / '), ('웹 버튼 → ', '웹 버튼 / '),
    ('종류 인식 → ', '종류 인식 후 '), ('웹에서 시작 → ', '웹에서 시작, '), ('꺼내 인식 → ', '꺼내 인식 후 '),
    ('라벨링 → YOLO', '라벨링 후 YOLO'),
    ('5 · 10 · 15개 → 8/9 · 9/9 · 8/9', '5, 10, 15개: 8/9, 9/9, 8/9'),
    ('한계 · 향후 과제', '한계 및 향후 과제'),
    ('최저(1/3) → ', '최저(1/3), '), ('5/12 → 시연 사이', '5/12, 시연 사이'),
    ('몰림 → 시연 보강', '몰림, 시연 보강'), ('가장 낮음 → ', '가장 낮음, '),
    ('이송 → 복귀', '이송 후 복귀'), ('사무용품 → 공장 부품', '사무용품에서 공장 부품으로'),
    ('실패 기록 → 데이터 보강 근거', '실패 기록을 데이터 보강에 활용'),
    ('자동화 → 작업자는', '자동화로 작업자는'), ('WMS 연동 → ', 'WMS 연동으로 '),
    ('작업 기록 API → ', '작업 기록 API로 '), ('불가 → ACT 유지', '불가, ACT 유지'),
    ('ACT뿐 → 유지', 'ACT뿐이라 유지'), ('(대응 전 → 후)', '(대응 전/후)'),
    ('재학습 → 바로 출발', '재학습, 바로 출발'), ('빗나감 → ', '빗나감, '),
    ('리더 팔 시연 → ', '리더 팔 시연으로 '), ('습관 학습 → 대기 자르기', '습관 학습, 대기 자르기'),
]
_CIRC = dict(zip('①②③④⑤⑥⑦⑧⑨', '123456789'))
_NUM_ARROW = re.compile(r'[\d%°]\s*→\s*[\dv(]|[\d%°]\s*→\s*\*\*')


# ---------------------------------------------------------------- 문구 정리 (검토 후 확정, 문구_변경_제안.md 1~24)
SLOGAN = '프로그래밍하는 로봇에서, 보고 배우는 로봇으로'
WORD_FIX = [
    ('문제 (Problem)', '문제'), ('해결 (Solution)', '해결 방안'), ('제품 구성 (System)', '제품 구성'), ('성과 (Outcome)', '성과'),
    ('엔지니어 없이 품목 추가', '현장 작업자가 품목 추가'), ('같은 구조로 새 현장', '다른 현장에 같은 구조 적용'),
    ('설정만 바꿔 재배치', '웹 설정으로 작업 변경'),
    ('품목이 바뀌어도 현장 작업자가 시연으로 가르치는 로봇으로 다품종 소량 현장도 자동화 가능',
     '품목이 바뀌어도 시연만으로 대응할 수 있어 다품종 소량 현장 적용 가능성 확인'),
    ('왜 학습형 로봇(Physical AI)인가', '학습형 로봇의 필요성'), ('문제 한 줄 요약', '요약'),
    ('한 번의 정리는 사람이 빠르고, 매일 반복되는 분류 시간에서 로봇의 효과가 나는 구조',
     '1회 처리 속도는 사람이 빠르나, 매일 반복되는 분류 시간 절감 효과 기대'),
    ('사람이 집어 보이면 로봇이 배우는 구조: 보기(YOLO), 판단(작업 규칙), 집기(ACT)',
     '사람의 시연을 학습해 인식(YOLO), 작업 판단, 파지(ACT)를 수행하는 구조'),
    ('WMS 연동만 다음 단계로 남음', 'WMS 연동은 다음 단계에서 진행'),
    ('남은 실패는 시연이 없는 가장자리에 몰림', '잔여 실패는 시연이 부족한 가장자리에 집중'),
    ('현장 체감', '현장 변화'),
    ('출발 못 하고 꿈틀', '출발 지연'), ('멈칫멈칫', '동작 중 끊김'), ('전환 때 움찔', '동작 전환 시 튐'),
    ('물병 앞에서 움찔거리기만 하고 출발하지 않음', '물병 앞에서 출발하지 못하고 제자리 미세 동작 반복'),
    ('원격 조종 갑자기 안 됨', '원격 조종 불가'), ('쉬고 나면 작업대 카메라 안 열림', '대기 후 작업대 카메라 연결 실패'),
    ('카메라 조금만 움직여도 실패 증가', '카메라 위치 변화 시 실패 증가'),
    ('써 본 방법 5가지', '시도한 방법 5가지'),
    ('집어 보이면', '시연하면'), ('집어 보임', '시연'),
    ('텔레오퍼레이션, 리더 팔로 조종', '리더 팔로 원격 조종'), ('텔레오퍼레이션', '원격 조종'),
    ('작업대(head), 손목(wrist) 카메라', '작업대, 손목 카메라'), ('(DAgger)', ''),
    ('실물 이전(sim-to-real)', '실물 적용'), ('sim-to-real', '시뮬레이션 학습'),
    ('정책으로', '모델로'), ('정책', '모델'),
    ('학습 파이프라인', '학습 과정'), ('백그라운드 예측', '다음 동작 미리 계산'), ('배경 덮기', '배경 가림'),
    ('이어 학습', '추가 학습'),
]


def wfix(t):
    for a, b in WORD_FIX:
        t = t.replace(a, b)
    return t


def clean(t):
    if not t or t == '→':           # 흐름도의 화살표 글자는 유지
        return t
    for a, b in SYM_FIX:
        t = t.replace(a, b)
    t = re.sub(r'^→\s*', '', t)
    t = t.replace('↕', '').replace('—', '-').strip() if '↕' in t else t.replace('—', '-')
    for k, v in _CIRC.items():
        t = t.replace(k + ' ', v + '. ').replace(k, v + '.')
    t = re.sub(r'^(부록 [A-H]) · ', r'\1. ', t)
    t = re.sub(r'^([AB]) · ', lambda m: m.group(1) + '. ', t)
    t = re.sub(r'^(\d단계) · (.+)$', r'\1 (\2)', t)
    t = re.sub(r'^(\d) · ', r'\1. ', t)
    t = re.sub(r'\s{2,}·\s{2,}', '  |  ', t)
    t = t.replace(' · ', ', ').replace('·', '/')
    return wfix(t)


def clean_deck(prs):
    left = []
    def tf_fix(tf):
        for p in tf.paragraphs:
            rs = p.runs
            if not rs: continue
            whole = wfix(''.join(r.text for r in rs))
            for r in rs: r.text = clean(r.text)
            if len(rs) > 1 and wfix(''.join(r.text for r in rs)) != ''.join(r.text for r in rs) or                     wfix(''.join(r.text for r in rs)) != whole and whole != ''.join(r.text for r in rs) and len(rs) > 1:
                full = wfix(clean(''.join(r.text for r in rs)))
                rs[0].text = full
                for r in rs[1:]: r.text = ''
            for r in rs:
                if '→' in r.text and r.text != '→' and not _NUM_ARROW.search(r.text):
                    left.append(r.text)
    for slide in prs.slides:
        for sh in slide.shapes:
            if sh.has_text_frame and sh.name == 'SlideTitle':   # 제목은 쉼표 대신 쌍점
                for r in sh.text_frame.paragraphs[0].runs:
                    t = re.sub(r'^(부록 [A-H]) · ', lambda m: m.group(1) + '. ', r.text)
                    for a, b in (('도입 사양 · 비용', '도입 사양 및 비용'), ('한계 · 향후 과제', '한계 및 향후 과제'),
                                 ('시연 수집 · 데이터 보강', '시연 수집 및 데이터 보강')):
                        t = t.replace(a, b)
                    r.text = t.replace(' · ', ': ')
            if sh.has_text_frame and sh.text_frame.text.strip() == SLOGAN:
                sh._element.getparent().remove(sh._element); continue
            if sh.has_text_frame: tf_fix(sh.text_frame)
            if getattr(sh, 'has_table', False) and sh.has_table:
                for row in sh.table.rows:
                    for c in row.cells: tf_fix(c.text_frame)
    for t in left: print('  [남은 화살표]', t)


# ---------------------------------------------------------------- 템플릿 예시 장(2~9) 삭제
sldIdLst = prs.slides._sldIdLst
for sid in list(sldIdLst)[1:9]:
    prs.part.drop_rel(sid.get(qn('r:id')))
    sldIdLst.remove(sid)

NOTES2 = json.load(open(os.path.join(ASSET, 'notes_v2.json'), encoding='utf-8'))
for i, slide in enumerate(prs.slides, 1):
    if str(i) in NOTES2:
        slide.notes_slide.notes_text_frame.text = NOTES2[str(i)]
# 표지 · 마무리 장(템플릿 복사본)의 글꼴도 통일
for slide in (prs.slides[0], prs.slides[len(prs.slides) - 1]):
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

# 순서: 표지 → 본편(문제~일정) → 핵심 요약 → 감사합니다 → 부록 A~H
ids = list(sldIdLst)            # [표지, 요약, 본편 15장, 예상 질문, 부록 8장, 마무리]
N_MAIN = 16
new = [ids[0]] + ids[2:2 + N_MAIN] + [ids[1], ids[-1]] + ids[2 + N_MAIN:-1]
for el in ids: sldIdLst.remove(el)
for el in new: sldIdLst.append(el)
for i, slide in enumerate(prs.slides, 1):
    for sh in slide.shapes:
        if sh.name == 'PageNo':
            sh.text_frame.paragraphs[0].runs[0].text = str(i)
clean_deck(prs)
prs.save(OUT)
print('saved', OUT, len(prs.slides), 'slides')


# ================================================================ 요약본 (이사님 미팅본 구조, 12장)
# 표지 → 문제 → 해결·구성(신규) → 시연 → 차별성 → 성과 → 기대효과 → 도입 비용 → 추진 경과 → 감사
SUM_OUT = os.path.join(ROOT, 'ACT 기반 웨어하우스 관리 시스템_요약.pptx')
sl = new_slide('해결 (Solution)', '02  해결',
               '사람이 집어 보이면 로봇이 배우는 구조, 카메라 2대와 웹 관제 화면으로 운영',
               NOTES2.get('4', '') + '\n\n' + NOTES2.get('5', ''))
rect(sl, 0.8, 2.2, 18.4, 1.3, PANEL)
text(sl, 1.1, 2.33, 3.2, 0.45, '핵심 아이디어', size=20, bold=True)
text(sl, 1.1, 2.85, 17.8, 0.55,
     '리더 팔로 사람이 몇십 번 집어 보이면 → 학습 모델이 카메라 영상만 보고 팔 동작을 직접 생성 → 스스로 반복',
     size=15.5)
rect(sl, 0.8, 3.7, 12.0, 4.25, 'FFFFFF', LINE)
text(sl, 1.05, 3.82, 6, 0.4, '시스템 구성', size=17, bold=True)
fw = 2.05
for i, (im, h, d) in enumerate(flow):
    fx = 1.05 + i * (fw + 0.29)
    pic(sl, src(im), fx, 4.35, fw, 1.85, line=LINE)
    rect(sl, fx, 6.3, fw, 1.3, BAR if i == 3 else PANEL)
    text(sl, fx, 6.38, fw, 0.45, h, size=15, bold=True, align=PP_ALIGN.CENTER)
    text(sl, fx, 6.85, fw, 0.6, d, size=12.5, align=PP_ALIGN.CENTER)
    if i < 4: arrow(sl, fx + fw - 0.03, 6.65, 0.35, 0.5, 18)
rect(sl, 13.1, 3.7, 6.1, 4.25, BLACK)
text(sl, 13.4, 3.82, 5.6, 0.4, '웹 관제 (노트북 · 휴대폰)', size=17, bold=True, color='FFFFFF')
pic(sl, src('s11_5.png'), 13.4, 4.35, 5.5, 5.5 * 1536 / 2732)
text(sl, 13.4, 7.5, 5.6, 0.4, '시작 · 일시정지 · 중지 · 비상정지 · 작업 기록', size=13, color='FFFFFF')
pts = [('시연으로 학습', ['리더 팔 시연 → 학습 모델이 팔 동작 생성', '경로 프로그래밍 · 코드 수정 불필요']),
       ('새 품목 추가', ['사진 라벨링 + 종류당 시연 5~10회', '공장 부품 3종 8/9 ~ 9/9 검증']),
       ('안전 · 운영', ['비상정지: 그 자세로 즉시 정지', '못 집은 물품은 사람에게 넘김'])]
for i, (h, b) in enumerate(pts):
    panel(sl, 0.8 + i * 6.25, 8.15, 5.9, 2.0, h, b, size=15)

# 장 선택 · 순서 (전체본 순서 기준 번호, 마지막 = 신규 해결 장)
ids = list(sldIdLst)
pick = [1, 2, len(ids), 5, 11, 12, 14, 9, 15, 13, 17, 19]
order = [ids[n - 1] for n in pick]
for el in ids:
    sldIdLst.remove(el)
    if el not in order:
        prs.part.drop_rel(el.get(qn('r:id')))
for el in order: sldIdLst.append(el)
SUM_TAGS = {3: '02  해결', 4: '02  해결', 5: '03  시연', 6: '03  시연', 7: '04  차별성', 8: '05  성과', 9: '06  기대효과', 10: '07  도입 비용', 11: '08  일정'}
# 요약본(고객용) 전문 용어 정리
SUM_SUB = {k: v for k, v in {'ACT 정책으로 집어 들기': '학습된 동작으로 집어 들기', 'ACT 정책': '학습된 동작',
           '본 시스템 (ACT 모방학습)': '본 시스템 (시연 학습)', '8종 인식 (물병 0.95 · 펜 0.89)': '8종 인식'}.items()}
SUM_SUB = {clean(k): v for k, v in SUM_SUB.items()}
def _sub_runs(tf):
    for p in tf.paragraphs:
        for r in p.runs:
            if clean(r.text) in SUM_SUB: r.text = SUM_SUB[clean(r.text)]
for slide in prs.slides:
    for sh in slide.shapes:
        if sh.has_text_frame: _sub_runs(sh.text_frame)
        if getattr(sh, 'has_table', False) and sh.has_table:
            tbl = sh.table
            for row in tbl.rows:
                for c in row.cells: _sub_runs(c.text_frame)
            hdr = [c.text for c in tbl.rows[0].cells]
            if clean('관측 → 행동') in hdr:
                k = hdr.index(clean('관측 → 행동')); t = tbl._tbl
                cols = t.tblGrid.findall(qn('a:gridCol')); w = int(cols[k].get('w'))
                t.tblGrid.remove(cols[k])
                for tr in t.findall(qn('a:tr')): tr.remove(tr.findall(qn('a:tc'))[k])
                cols = t.tblGrid.findall(qn('a:gridCol'))
                for j in (2, 3): cols[j].set('w', str(int(cols[j].get('w')) + w // 2))
        if getattr(sh, 'has_chart', False) and sh.has_chart:
            ch = sh.chart; cats = list(ch.plots[0].categories)
            if any('kNN' in c for c in cats):
                cd = CategoryChartData()
                cd.categories = [c.replace('시연 재생 kNN', '시연 재생 방식').replace('ACT 기준', '초기 모델') for c in cats]
                cd.add_series('값', list(ch.plots[0].series[0].values))
                ch.replace_data(cd)
for i, slide in enumerate(prs.slides, 1):
    for sh in slide.shapes:
        if not sh.has_text_frame: continue
        r0 = sh.text_frame.paragraphs[0].runs
        if sh.name == 'PageNo': r0[0].text = str(i)
        elif sh.name == 'SecTag' and i in SUM_TAGS: r0[0].text = SUM_TAGS[i]
        elif sh.name == 'Footer': r0[0].text = r0[0].text.replace('PI 발표', 'PI 발표 요약')
clean_deck(prs)
prs.save(SUM_OUT)
print('saved', SUM_OUT, len(prs.slides), 'slides')
