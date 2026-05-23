import csv
import io
import os
from datetime import datetime
from flask import Flask, render_template, request, send_file
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

BROWN = colors.HexColor('#4A2C2A')
LIGHT_BROWN = colors.HexColor('#F5F0EE')
MID_BROWN = colors.HexColor('#D0C0BC')


def load_prices():
    prices = {}
    with open(os.path.join(BASE_DIR, 'prices.csv'), newline='') as f:
        for row in csv.DictReader(f):
            prices.setdefault(row['customer'], {})[row['item']] = float(row['unit_price'])
    return prices


def get_customers_and_items():
    prices = load_prices()
    customers = sorted(prices.keys())
    items = sorted({item for cp in prices.values() for item in cp})
    return customers, items


@app.route('/')
def index():
    customers, items = get_customers_and_items()
    return render_template('index.html', customers=customers, items=items)


@app.route('/invoice', methods=['POST'])
def invoice():
    prices = load_prices()
    customer = request.form.get('customer', '')
    _, items = get_customers_and_items()
    cp = prices.get(customer, {})

    lines = []
    for i, item in enumerate(items):
        raw = request.form.get(f'qty_{i}', '0')
        qty = int(raw) if raw.isdigit() else 0
        if qty > 0 and item in cp:
            up = cp[item]
            lines.append((item, qty, up, qty * up))

    if not lines:
        return '<p style="font-family:sans-serif">No items selected. <a href="/">Go back</a></p>', 400

    total = sum(l[3] for l in lines)
    inv_no = f"INV-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    inv_date = datetime.now().strftime('%d %B %Y')

    pdf_bytes = build_pdf(inv_no, inv_date, customer, lines, total)
    return send_file(
        pdf_bytes,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"{inv_no}.pdf"
    )


def build_pdf(inv_no, inv_date, customer, lines, total):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                             leftMargin=2*cm, rightMargin=2*cm,
                             topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    W = A4[0] - 4*cm

    def para(text, size=10, bold=False, align=TA_CENTER, color=colors.black, space_after=6):
        style = ParagraphStyle(
            '_',
            parent=styles['Normal'],
            fontSize=size,
            fontName='Helvetica-Bold' if bold else 'Helvetica',
            alignment=align,
            textColor=color,
            spaceAfter=space_after,
        )
        return Paragraph(text, style)

    story = [
        para("Coffee Distributors Pte Ltd", size=18, bold=True, space_after=4),
        para("123 Brew Street, Singapore 123456  |  Tel: +65 6123 4567", size=9,
             color=colors.grey, space_after=2),
        para("sales@coffeedistr.com.sg", size=9, color=colors.grey, space_after=12),
        Table([['']], colWidths=[W],
              style=[('LINEABOVE', (0, 0), (-1, -1), 1.5, BROWN)]),
        Spacer(1, 0.4*cm),
        para("TAX INVOICE", size=15, bold=True, space_after=16),
    ]

    meta = Table([
        [para("Invoice No.", bold=True, align=0, space_after=2),
         para(inv_no, align=0, space_after=2),
         para("Date", bold=True, align=0, space_after=2),
         para(inv_date, align=0, space_after=2)],
        [para("Bill To", bold=True, align=0, space_after=2),
         para(customer, align=0, space_after=2), '', ''],
    ], colWidths=[W*0.18, W*0.40, W*0.15, W*0.27])
    meta.setStyle(TableStyle([
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
    ]))
    story += [meta, Spacer(1, 0.5*cm)]

    t_data = [['Item', 'Qty', 'Unit Price (SGD)', 'Amount (SGD)']]
    for item, qty, up, amt in lines:
        t_data.append([item, str(qty), f"{up:.2f}", f"{amt:.2f}"])
    t_data.append(['', '', 'TOTAL', f"{total:.2f}"])

    items_table = Table(t_data, colWidths=[W*0.44, W*0.10, W*0.23, W*0.23])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), BROWN),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, LIGHT_BROWN]),
        ('GRID', (0, 0), (-1, -2), 0.5, MID_BROWN),
        ('LINEABOVE', (0, -1), (-1, -1), 1.5, BROWN),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING', (0, 0), (0, -1), 8),
        ('RIGHTPADDING', (-1, 0), (-1, -1), 8),
    ]))
    story += [items_table, Spacer(1, 1.5*cm),
              para("Thank you for your business!", size=10, color=colors.grey)]

    doc.build(story)
    buffer.seek(0)
    return buffer


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', debug=False, port=port)
