"""
文房具管理・発注システム メインアプリケーション。
持出記録→在庫チェック→稟議書作成→承認→PDF/CSV出力の一連の業務フローを管理する。
"""
import os
import csv
import io
import datetime
from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    jsonify, send_file, g
)
from database import get_db, init_db
from price_search import search_product_price

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'bunbougu-system-dev-key-2026')


def db():
    """リクエストスコープのDB接続を取得する。"""
    if 'db' not in g:
        g.db = get_db()
    return g.db


@app.teardown_appcontext
def close_db(exception):
    """リクエスト終了時にDB接続を閉じる。"""
    conn = g.pop('db', None)
    if conn:
        conn.close()


# ==================== ダッシュボード ====================

@app.route('/')
def index():
    """ダッシュボード：在庫アラートと最近の持出を表示する。"""
    conn = db()
    # 発注が必要な商品
    alerts = conn.execute("""
        SELECT * FROM inventory
        WHERE order_threshold > 0 AND remaining <= order_threshold
        ORDER BY remaining ASC
    """).fetchall()
    # 最近の持出
    recent = conn.execute("""
        SELECT * FROM checkout_records ORDER BY date DESC, id DESC LIMIT 10
    """).fetchall()
    # 未承認の稟議書
    pending_ringi = conn.execute("""
        SELECT * FROM ringi WHERE status IN ('draft', 'pending') ORDER BY created_at DESC
    """).fetchall()
    return render_template('index.html', alerts=alerts, recent=recent, pending_ringi=pending_ringi)


# ==================== 商品一覧 ====================

@app.route('/products')
def products():
    """商品一覧を表示する。"""
    items = db().execute("SELECT * FROM products ORDER BY CAST(code AS INTEGER)").fetchall()
    return render_template('products.html', products=items)


@app.route('/products/add', methods=['POST'])
def product_add():
    """商品を新規追加する。"""
    conn = db()
    code = request.form['code'].strip()
    name = request.form['product_name'].strip()
    site = request.form.get('site', '').strip()
    formal = request.form.get('formal_name', '').strip()
    if not code or not name:
        flash('コードと商品名は必須です。', 'error')
        return redirect(url_for('products'))
    conn.execute(
        "INSERT OR REPLACE INTO products (code, product_name, site, formal_name) VALUES (?, ?, ?, ?)",
        (code, name, site, formal)
    )
    conn.commit()
    flash(f'商品「{name}」を登録しました。', 'success')
    return redirect(url_for('products'))


@app.route('/products/edit', methods=['POST'])
def product_edit():
    """商品情報を更新する。"""
    conn = db()
    code = request.form['code'].strip()
    name = request.form['product_name'].strip()
    site = request.form.get('site', '').strip()
    formal = request.form.get('formal_name', '').strip()
    if not name:
        flash('商品名は必須です。', 'error')
        return redirect(url_for('products'))
    conn.execute(
        "UPDATE products SET product_name = ?, site = ?, formal_name = ? WHERE code = ?",
        (name, site, formal, code)
    )
    # 在庫チェック表の商品名も同期更新
    conn.execute(
        "UPDATE inventory SET product_name = ? WHERE code = ?",
        (name, code)
    )
    conn.commit()
    flash(f'商品「{name}」を更新しました。', 'success')
    return redirect(url_for('products'))


@app.route('/products/delete', methods=['POST'])
def product_delete():
    """商品を削除する。"""
    conn = db()
    code = request.form['code'].strip()
    product = conn.execute("SELECT product_name FROM products WHERE code = ?", (code,)).fetchone()
    if not product:
        flash('商品が見つかりません。', 'error')
        return redirect(url_for('products'))
    # 関連データがある場合は削除を警告して取り消し
    in_use = conn.execute(
        "SELECT COUNT(*) FROM checkout_records WHERE code = ?", (code,)
    ).fetchone()[0]
    if in_use > 0:
        flash(f'商品「{product["product_name"]}」は持出記録に使用されているため削除できません。', 'error')
        return redirect(url_for('products'))
    conn.execute("DELETE FROM inventory WHERE code = ?", (code,))
    conn.execute("DELETE FROM products WHERE code = ?", (code,))
    conn.commit()
    flash(f'商品「{product["product_name"]}」を削除しました。', 'success')
    return redirect(url_for('products'))


# ==================== 持出明細表 ====================

@app.route('/checkout')
def checkout():
    """持出明細表を表示する。"""
    conn = db()
    records = conn.execute("""
        SELECT * FROM checkout_records ORDER BY date DESC, id DESC
    """).fetchall()
    products_list = conn.execute(
        "SELECT code, product_name FROM products ORDER BY CAST(code AS INTEGER)"
    ).fetchall()
    return render_template('checkout.html', records=records, products=products_list)


@app.route('/checkout/add', methods=['POST'])
def checkout_add():
    """持出を記録し、在庫を自動更新する。"""
    conn = db()
    code = request.form['code'].strip()
    date_str = request.form['date'].strip()
    usage = int(request.form.get('usage', 0))
    supply = int(request.form.get('supply', 0))
    user_name = request.form.get('user_name', '').strip()
    note = request.form.get('note', '').strip()

    # 商品名を取得
    product = conn.execute("SELECT product_name FROM products WHERE code = ?", (code,)).fetchone()
    if not product:
        flash('商品が見つかりません。', 'error')
        return redirect(url_for('checkout'))
    product_name = product['product_name']
    year = int(date_str[:4]) if date_str else datetime.date.today().year

    conn.execute(
        """INSERT INTO checkout_records (year, date, code, product_name, supply, usage, user_name, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (year, date_str, code, product_name, supply, usage, user_name, note)
    )

    # 在庫チェック表を更新
    inv = conn.execute("SELECT * FROM inventory WHERE code = ?", (code,)).fetchone()
    if inv:
        new_remaining = inv['remaining'] - usage + supply
        new_usage = inv['usage_count'] + usage
        new_supply = inv['supply_count'] + supply
        conn.execute(
            """UPDATE inventory SET remaining = ?, usage_count = ?, supply_count = ?
               WHERE code = ?""",
            (new_remaining, new_usage, new_supply, code)
        )
    else:
        # 在庫チェック表に未登録の場合、新規挿入
        conn.execute(
            """INSERT INTO inventory
               (code, product_name, stock_no, initial_stock, order_quantity, remaining,
                order_threshold, supply_count, usage_count, note)
               VALUES (?, ?, ?, 0, 10, ?, 0, ?, ?, '新規追加')""",
            (code, product_name, 0, -usage + supply, supply, usage)
        )

    conn.commit()
    flash(f'持出を記録しました：{product_name} (使用: {usage})', 'success')

    # 在庫アラート確認
    inv = conn.execute("SELECT * FROM inventory WHERE code = ?", (code,)).fetchone()
    if inv and inv['order_threshold'] > 0 and inv['remaining'] <= inv['order_threshold']:
        flash(f'⚠ {product_name}の在庫が発注基準数以下です（残: {inv["remaining"]}）。稟議書を作成してください。', 'warning')

    return redirect(url_for('checkout'))


@app.route('/checkout/delete/<int:record_id>', methods=['POST'])
def checkout_delete(record_id):
    """持出記録を削除し、在庫を元に戻す。"""
    conn = db()
    record = conn.execute("SELECT * FROM checkout_records WHERE id = ?", (record_id,)).fetchone()
    if not record:
        flash('記録が見つかりません。', 'error')
        return redirect(url_for('checkout'))
    # 在庫を逆算して戻す
    inv = conn.execute("SELECT * FROM inventory WHERE code = ?", (record['code'],)).fetchone()
    if inv:
        restored = inv['remaining'] + record['usage'] - record['supply']
        new_usage = inv['usage_count'] - record['usage']
        new_supply = inv['supply_count'] - record['supply']
        conn.execute(
            "UPDATE inventory SET remaining = ?, usage_count = ?, supply_count = ? WHERE code = ?",
            (restored, max(0, new_usage), max(0, new_supply), record['code'])
        )
    conn.execute("DELETE FROM checkout_records WHERE id = ?", (record_id,))
    conn.commit()
    flash(f'持出記録（{record["product_name"]}）を削除し、在庫を戻しました。', 'success')
    return redirect(url_for('checkout'))


# ==================== 在庫チェック表 ====================

@app.route('/inventory')
def inventory():
    """在庫チェック表を表示する。"""
    items = db().execute("""
        SELECT i.*, p.site, p.formal_name FROM inventory i
        LEFT JOIN products p ON i.code = p.code
        ORDER BY CAST(i.code AS INTEGER)
    """).fetchall()
    return render_template('inventory.html', items=items)


@app.route('/inventory/update', methods=['POST'])
def inventory_update():
    """在庫情報を更新する。"""
    conn = db()
    code = request.form['code']
    conn.execute(
        """UPDATE inventory SET order_quantity = ?, order_threshold = ?, note = ?
           WHERE code = ?""",
        (
            int(request.form.get('order_quantity', 10)),
            int(request.form.get('order_threshold', 0)),
            request.form.get('note', ''),
            code
        )
    )
    conn.commit()
    flash('在庫情報を更新しました。', 'success')
    return redirect(url_for('inventory'))


# ==================== 稟議書 ====================

@app.route('/ringi')
def ringi_list():
    """稟議書一覧を表示する。"""
    ringis = db().execute("SELECT * FROM ringi ORDER BY created_at DESC").fetchall()
    return render_template('ringi_list.html', ringis=ringis)


@app.route('/ringi/create_manual', methods=['POST'])
def ringi_create_manual():
    """空の稟議書を手動で作成する。"""
    conn = db()
    conn.execute(
        "INSERT INTO ringi (order_date, status) VALUES (?, 'draft')",
        (datetime.date.today().isoformat(),)
    )
    ringi_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()
    flash('新しい稟議書を作成しました。品目を追加してください。', 'success')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


@app.route('/ringi/<int:ringi_id>/delete', methods=['POST'])
def ringi_delete(ringi_id):
    """稟議書を削除する（下書き・却下のみ）。"""
    conn = db()
    ringi = conn.execute("SELECT * FROM ringi WHERE id = ?", (ringi_id,)).fetchone()
    if not ringi:
        flash('稟議書が見つかりません。', 'error')
        return redirect(url_for('ringi_list'))
    if ringi['status'] == 'approved':
        flash('承認済みの稟議書は削除できません。', 'error')
        return redirect(url_for('ringi_list'))
    conn.execute("DELETE FROM ringi_items WHERE ringi_id = ?", (ringi_id,))
    conn.execute("DELETE FROM ringi WHERE id = ?", (ringi_id,))
    conn.commit()
    flash(f'稟議書 #{ringi_id} を削除しました。', 'success')
    return redirect(url_for('ringi_list'))


@app.route('/ringi/new')
def ringi_new():
    """在庫不足商品から稟議書を自動作成する。"""
    conn = db()
    # 発注が必要な商品を自動抽出
    alerts = conn.execute("""
        SELECT i.*, p.site, p.formal_name FROM inventory i
        LEFT JOIN products p ON i.code = p.code
        WHERE i.order_threshold > 0 AND i.remaining <= i.order_threshold
    """).fetchall()

    conn.execute(
        "INSERT INTO ringi (order_date, status) VALUES (?, 'draft')",
        (datetime.date.today().isoformat(),)
    )
    ringi_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    for idx, item in enumerate(alerts, 1):
        conn.execute(
            """INSERT INTO ringi_items
               (ringi_id, item_no, site, product_name, quantity, unit_price, amount,
                is_new, purpose, requester, code)
               VALUES (?, ?, ?, ?, ?, 0, 0, 0, '', '', ?)""",
            (
                ringi_id, idx,
                item['site'] or '', item['formal_name'] or item['product_name'],
                item['order_quantity'], item['code']
            )
        )

    conn.commit()
    flash('在庫不足商品から稟議書を作成しました。', 'success')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


@app.route('/ringi/<int:ringi_id>')
def ringi_edit(ringi_id):
    """稟議書を編集する。"""
    conn = db()
    ringi = conn.execute("SELECT * FROM ringi WHERE id = ?", (ringi_id,)).fetchone()
    if not ringi:
        flash('稟議書が見つかりません。', 'error')
        return redirect(url_for('ringi_list'))
    items = conn.execute(
        "SELECT * FROM ringi_items WHERE ringi_id = ? ORDER BY item_no", (ringi_id,)
    ).fetchall()
    products_list = conn.execute(
        "SELECT code, product_name, site, formal_name FROM products ORDER BY CAST(code AS INTEGER)"
    ).fetchall()
    return render_template('ringi_edit.html', ringi=ringi, items=items, products=products_list)


@app.route('/ringi/<int:ringi_id>/add_item', methods=['POST'])
def ringi_add_item(ringi_id):
    """稟議書に品目を追加する。"""
    conn = db()
    code = request.form.get('code', '').strip()
    product_name = request.form.get('product_name', '').strip()
    site = request.form.get('site', '').strip()
    quantity = int(request.form.get('quantity', 1))
    is_new = 1 if request.form.get('is_new') else 0
    purpose = request.form.get('purpose', '').strip()
    requester = request.form.get('requester', '').strip()

    if code:
        p = conn.execute("SELECT * FROM products WHERE code = ?", (code,)).fetchone()
        if p:
            product_name = p['formal_name'] or p['product_name']
            site = p['site']

    max_no = conn.execute(
        "SELECT COALESCE(MAX(item_no), 0) FROM ringi_items WHERE ringi_id = ?", (ringi_id,)
    ).fetchone()[0]

    conn.execute(
        """INSERT INTO ringi_items
           (ringi_id, item_no, site, product_name, quantity, unit_price, amount,
            is_new, purpose, requester, code)
           VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?)""",
        (ringi_id, max_no + 1, site, product_name, quantity, is_new, purpose, requester, code)
    )
    conn.commit()
    flash('品目を追加しました。', 'success')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


@app.route('/ringi/<int:ringi_id>/update_item/<int:item_id>', methods=['POST'])
def ringi_update_item(ringi_id, item_id):
    """稟議書の品目を更新する。"""
    conn = db()
    unit_price = int(request.form.get('unit_price', 0))
    quantity = int(request.form.get('quantity', 1))
    amount = unit_price * quantity
    search_url = request.form.get('search_url', '')
    approved = 1 if request.form.get('approved') else 0

    conn.execute(
        """UPDATE ringi_items
           SET unit_price = ?, quantity = ?, amount = ?, search_url = ?, approved = ?,
               purpose = ?, requester = ?
           WHERE id = ? AND ringi_id = ?""",
        (
            unit_price, quantity, amount, search_url, approved,
            request.form.get('purpose', ''), request.form.get('requester', ''),
            item_id, ringi_id
        )
    )
    conn.commit()
    flash('品目を更新しました。', 'success')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


@app.route('/ringi/<int:ringi_id>/delete_item/<int:item_id>', methods=['POST'])
def ringi_delete_item(ringi_id, item_id):
    """稟議書の品目を削除する。"""
    conn = db()
    conn.execute("DELETE FROM ringi_items WHERE id = ? AND ringi_id = ?", (item_id, ringi_id))
    conn.commit()
    flash('品目を削除しました。', 'success')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


@app.route('/ringi/<int:ringi_id>/search_price/<int:item_id>', methods=['POST'])
def ringi_search_price(ringi_id, item_id):
    """インターネットから単価を検索する。"""
    conn = db()
    item = conn.execute("SELECT * FROM ringi_items WHERE id = ?", (item_id,)).fetchone()
    if not item:
        return jsonify({'error': '品目が見つかりません'}), 404

    result = search_product_price(item['product_name'], item['site'])
    if result:
        conn.execute(
            "UPDATE ringi_items SET unit_price = ?, amount = ?, search_url = ? WHERE id = ?",
            (result['price'], result['price'] * item['quantity'], result['url'], item_id)
        )
        conn.commit()
        return jsonify({
            'success': True,
            'price': result['price'],
            'amount': result['price'] * item['quantity'],
            'url': result['url'],
            'title': result.get('title', '')
        })
    return jsonify({'error': '価格が見つかりませんでした。手動で入力してください。'}), 404


@app.route('/ringi/<int:ringi_id>/approve', methods=['POST'])
def ringi_approve(ringi_id):
    """稟議書を承認し、在庫チェック表に反映する。"""
    conn = db()
    approved_by = request.form.get('approved_by', '').strip()
    conn.execute(
        "UPDATE ringi SET status = 'approved', approved_by = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
        (approved_by, ringi_id)
    )

    # 承認された品目の在庫を更新
    items = conn.execute(
        "SELECT * FROM ringi_items WHERE ringi_id = ? AND approved = 1", (ringi_id,)
    ).fetchall()

    for item in items:
        code = item['code']
        if not code:
            continue
        inv = conn.execute("SELECT * FROM inventory WHERE code = ?", (code,)).fetchone()
        if inv:
            new_remaining = inv['remaining'] + item['quantity']
            new_supply = inv['supply_count'] + item['quantity']
            conn.execute(
                "UPDATE inventory SET remaining = ?, supply_count = ? WHERE code = ?",
                (new_remaining, new_supply, code)
            )
        elif item['is_new']:
            # 新規商品：在庫チェック表に挿入
            max_no = conn.execute("SELECT COALESCE(MAX(stock_no), 0) FROM inventory").fetchone()[0]
            conn.execute(
                """INSERT INTO inventory
                   (code, product_name, stock_no, initial_stock, order_quantity, remaining,
                    order_threshold, supply_count, usage_count, note)
                   VALUES (?, ?, ?, 0, ?, ?, 0, ?, 0, '新規追加')""",
                (code, item['product_name'], max_no + 1,
                 item['quantity'], item['quantity'], item['quantity'])
            )

    conn.commit()
    flash('稟議書を承認しました。在庫を更新しました。', 'success')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


@app.route('/ringi/<int:ringi_id>/reject', methods=['POST'])
def ringi_reject(ringi_id):
    """稟議書を却下する。"""
    conn = db()
    conn.execute(
        "UPDATE ringi SET status = 'rejected', updated_at = datetime('now', 'localtime') WHERE id = ?",
        (ringi_id,)
    )
    conn.commit()
    flash('稟議書を却下しました。', 'info')
    return redirect(url_for('ringi_edit', ringi_id=ringi_id))


# ==================== PDF出力 ====================

@app.route('/ringi/<int:ringi_id>/pdf')
def ringi_pdf(ringi_id):
    """稟議書をPDF出力する。"""
    from pdf_generator import generate_ringi_pdf
    conn = db()
    ringi = conn.execute("SELECT * FROM ringi WHERE id = ?", (ringi_id,)).fetchone()
    items = conn.execute(
        "SELECT * FROM ringi_items WHERE ringi_id = ? ORDER BY item_no", (ringi_id,)
    ).fetchall()

    pdf_buffer = generate_ringi_pdf(ringi, items)
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'稟議書_{ringi_id}_{datetime.date.today().isoformat()}.pdf'
    )


# ==================== CSV出力 ====================

@app.route('/ringi/<int:ringi_id>/csv')
def ringi_csv(ringi_id):
    """発注品目をCSV出力する。"""
    conn = db()
    items = conn.execute(
        "SELECT * FROM ringi_items WHERE ringi_id = ? AND approved = 1 ORDER BY item_no",
        (ringi_id,)
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['コード', '商品名', '購入先', '数量', '単価', '金額', 'URL'])
    for item in items:
        writer.writerow([
            item['code'], item['product_name'], item['site'],
            item['quantity'], item['unit_price'], item['amount'], item['search_url']
        ])

    buf = io.BytesIO()
    buf.write(output.getvalue().encode('utf-8-sig'))
    buf.seek(0)
    return send_file(
        buf,
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'発注リスト_{ringi_id}_{datetime.date.today().isoformat()}.csv'
    )


# ==================== 起動 ====================

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
