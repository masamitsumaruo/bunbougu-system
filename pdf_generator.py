"""
稟議書PDF生成モジュール。
ReportLabを使用して日本語対応のPDFを出力する。
"""
import io
import os
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# 日本語フォントの実際の登録名（Noneの場合は未登録）
_JP_FONT_NAME: str | None = None


def register_japanese_font() -> str:
    """
    日本語フォントを登録し、使用するフォント名を返す。

    Returns:
        登録されたフォント名。日本語フォントが見つからない場合は 'Helvetica'
    """
    global _JP_FONT_NAME
    if _JP_FONT_NAME is not None:
        return _JP_FONT_NAME

    # フォント候補リスト（Windows / Linux Docker 両対応）
    font_paths = [
        # Windows
        'C:/Windows/Fonts/msgothic.ttc',
        'C:/Windows/Fonts/meiryo.ttc',
        'C:/Windows/Fonts/YuGothR.ttc',
        'C:/Windows/Fonts/msmincho.ttc',
        # Linux（Dockerコンテナ: fonts-noto-cjk）
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc',
        '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
    ]
    for font_path in font_paths:
        if os.path.exists(font_path):
            try:
                pdfmetrics.registerFont(TTFont('JapaneseFont', font_path, subfontIndex=0))
                _JP_FONT_NAME = 'JapaneseFont'
                return _JP_FONT_NAME
            except Exception:
                continue

    # 日本語フォントが見つからない場合はフォールバック
    _JP_FONT_NAME = 'Helvetica'
    return _JP_FONT_NAME


def generate_ringi_pdf(ringi, items):
    """
    稟議書のPDFを生成する。

    Args:
        ringi: 稟議書レコード
        items: 稟議書明細リスト

    Returns:
        BytesIOバッファ
    """
    font_name = register_japanese_font()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=15*mm, bottomMargin=15*mm,
                            leftMargin=15*mm, rightMargin=15*mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'TitleJP', parent=styles['Title'], fontName=font_name, fontSize=16,
        spaceAfter=10*mm
    )
    normal_style = ParagraphStyle(
        'NormalJP', parent=styles['Normal'], fontName=font_name, fontSize=9
    )

    elements = []

    # タイトル
    elements.append(Paragraph('事務用品・消耗品購入稟議書', title_style))

    # 注文日・承認情報
    order_date = ringi['order_date'] or ''
    status_text = {'draft': '下書き', 'pending': '承認待ち', 'approved': '承認済み',
                   'rejected': '却下', 'imported': 'インポート済み'}.get(ringi['status'], ringi['status'])
    info_data = [
        [Paragraph(f'注文日: {order_date}', normal_style),
         Paragraph(f'状態: {status_text}', normal_style),
         Paragraph(f'承認者: {ringi["approved_by"] or ""}', normal_style)]
    ]
    info_table = Table(info_data, colWidths=[60*mm, 50*mm, 60*mm])
    info_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 5*mm))

    # 品目テーブル
    header = [
        Paragraph('No', normal_style),
        Paragraph('購入先', normal_style),
        Paragraph('商品名', normal_style),
        Paragraph('個数', normal_style),
        Paragraph('単価', normal_style),
        Paragraph('金額', normal_style),
        Paragraph('新規', normal_style),
        Paragraph('使用目的', normal_style),
        Paragraph('依頼者', normal_style),
    ]
    data = [header]
    total = 0

    for item in items:
        amount = item['amount'] or 0
        total += amount
        data.append([
            Paragraph(str(item['item_no']), normal_style),
            Paragraph(str(item['site'] or ''), normal_style),
            Paragraph(str(item['product_name'] or ''), normal_style),
            Paragraph(str(item['quantity'] or ''), normal_style),
            Paragraph(f"¥{item['unit_price']:,}" if item['unit_price'] else '', normal_style),
            Paragraph(f"¥{amount:,}" if amount else '', normal_style),
            Paragraph('○' if item['is_new'] else '', normal_style),
            Paragraph(str(item['purpose'] or ''), normal_style),
            Paragraph(str(item['requester'] or ''), normal_style),
        ])

    # 合計行
    data.append([
        '', '', Paragraph('合計', normal_style), '', '', Paragraph(f'¥{total:,}', normal_style),
        '', '', ''
    ])

    col_widths = [10*mm, 22*mm, 55*mm, 12*mm, 18*mm, 20*mm, 10*mm, 20*mm, 15*mm]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ('FONT', (0, 0), (-1, -1), font_name, 8),
        ('GRID', (0, 0), (-1, -2), 0.5, colors.black),
        ('BACKGROUND', (0, 0), (-1, 0), colors.Color(0.9, 0.9, 0.95)),
        ('ALIGN', (3, 1), (5, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEABOVE', (0, -1), (-1, -1), 1.5, colors.black),
        ('FONT', (0, -1), (-1, -1), font_name, 9),
    ]))
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)
    return buffer
