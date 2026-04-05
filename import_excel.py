"""
Excelファイルから既存データをインポートするスクリプト。
事務用品持出明細表.xlsxの全シートを読み込み、SQLiteに格納する。
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from openpyxl import load_workbook
from database import get_db, init_db


def import_all(excel_path):
    """Excelファイルから全データをインポートする。"""
    init_db()
    wb = load_workbook(excel_path, data_only=True)
    conn = get_db()

    import_products(conn, wb['商品一覧'])
    import_inventory(conn, wb['在庫チェック表(発注担当者用)'])
    import_checkout(conn, wb['持出明細表'])
    import_ringi(conn, wb['稟議書'])

    conn.commit()
    conn.close()
    print("インポート完了")


def import_products(conn, ws):
    """商品一覧シートをインポートする。"""
    conn.execute("DELETE FROM products")
    for row in ws.iter_rows(min_row=2, values_only=True):
        code, name, site, formal = row[0], row[1], row[2], row[3]
        if code is None or name is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO products (code, product_name, site, formal_name) VALUES (?, ?, ?, ?)",
            (str(code), str(name), str(site or ''), str(formal or ''))
        )
    print(f"  商品一覧: {conn.execute('SELECT COUNT(*) FROM products').fetchone()[0]}件")


def import_inventory(conn, ws):
    """在庫チェック表をインポートする。"""
    conn.execute("DELETE FROM inventory")
    for row in ws.iter_rows(min_row=3, values_only=False):
        vals = {c.column_letter: c.value for c in row}
        name = vals.get('B')
        no = vals.get('C')
        if name is None or no is None:
            continue
        # 商品一覧に存在するか確認し、なければ追加
        code = str(no)
        existing = conn.execute("SELECT code FROM products WHERE code = ?", (code,)).fetchone()
        if not existing:
            conn.execute(
                "INSERT INTO products (code, product_name, site, formal_name) VALUES (?, ?, '', '')",
                (code, str(name))
            )
        conn.execute(
            """INSERT OR REPLACE INTO inventory
               (code, product_name, stock_no, initial_stock, order_quantity, remaining,
                order_threshold, supply_count, usage_count, note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                code, str(name), no,
                vals.get('D') or 0, vals.get('E') or 10, vals.get('F') or 0,
                vals.get('J') or 0, vals.get('H') or 0, vals.get('I') or 0,
                str(vals.get('K') or '')
            )
        )
    print(f"  在庫: {conn.execute('SELECT COUNT(*) FROM inventory').fetchone()[0]}件")


def import_checkout(conn, ws):
    """持出明細表をインポートする。"""
    conn.execute("DELETE FROM checkout_records")
    current_year = None
    for row in ws.iter_rows(min_row=5, values_only=False):
        vals = {c.column_letter: c.value for c in row}
        if vals.get('B'):
            current_year = vals['B']
        date_val = vals.get('C')
        code = vals.get('D')
        if date_val is None or code is None:
            continue
        date_str = date_val.strftime('%Y-%m-%d') if hasattr(date_val, 'strftime') else str(date_val)
        conn.execute(
            """INSERT INTO checkout_records (year, date, code, product_name, supply, usage, user_name, note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                current_year or 2026, date_str, str(code),
                str(vals.get('E') or ''), vals.get('F') or 0,
                vals.get('G') or 0, str(vals.get('H') or ''), str(vals.get('I') or '')
            )
        )
    print(f"  持出明細: {conn.execute('SELECT COUNT(*) FROM checkout_records').fetchone()[0]}件")


def import_ringi(conn, ws):
    """稟議書をインポートする。"""
    conn.execute("DELETE FROM ringi_items")
    conn.execute("DELETE FROM ringi")
    has_data = False
    for row in ws.iter_rows(min_row=5, values_only=False):
        vals = {c.column_letter: c.value for c in row}
        if vals.get('B') or vals.get('C'):
            has_data = True
            break

    if has_data:
        conn.execute("INSERT INTO ringi (order_date, status) VALUES (date('now'), 'imported')")
        ringi_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for row in ws.iter_rows(min_row=5, values_only=False):
            vals = {c.column_letter: c.value for c in row}
            item_no = vals.get('A')
            if item_no is None:
                continue
            site = vals.get('B') or ''
            product_name = vals.get('C') or ''
            qty = vals.get('D') or 0
            price = vals.get('E') or 0
            amount = vals.get('F') or 0
            if not site and not product_name and qty == 0:
                continue
            conn.execute(
                """INSERT INTO ringi_items
                   (ringi_id, item_no, site, product_name, quantity, unit_price, amount,
                    is_new, purpose, requester, approved)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    ringi_id, item_no, str(site), str(product_name),
                    qty, price, amount,
                    1 if vals.get('G') else 0,
                    str(vals.get('H') or ''), str(vals.get('I') or ''), 0
                )
            )
    print(f"  稟議書: {conn.execute('SELECT COUNT(*) FROM ringi').fetchone()[0]}件")


if __name__ == '__main__':
    excel_file = os.path.join(os.path.dirname(__file__), '..', '事務用品持出明細表.xlsx')
    if len(sys.argv) > 1:
        excel_file = sys.argv[1]
    import_all(excel_file)
