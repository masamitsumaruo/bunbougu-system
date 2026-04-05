"""
データベース設定・初期化モジュール。
SQLiteを使用して文房具管理データを永続化する。
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'bunbougu.db')


def get_db():
    """DB接続を取得する。"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """テーブルを作成する。"""
    conn = get_db()
    conn.executescript("""
        -- 商品一覧マスタ
        CREATE TABLE IF NOT EXISTS products (
            code TEXT PRIMARY KEY,
            product_name TEXT NOT NULL,
            site TEXT DEFAULT '',
            formal_name TEXT DEFAULT ''
        );

        -- 在庫チェック表
        CREATE TABLE IF NOT EXISTS inventory (
            code TEXT PRIMARY KEY,
            product_name TEXT NOT NULL,
            stock_no INTEGER,
            initial_stock INTEGER DEFAULT 0,
            order_quantity INTEGER DEFAULT 10,
            remaining INTEGER DEFAULT 0,
            order_threshold INTEGER DEFAULT 0,
            supply_count INTEGER DEFAULT 0,
            usage_count INTEGER DEFAULT 0,
            note TEXT DEFAULT '',
            FOREIGN KEY (code) REFERENCES products(code)
        );

        -- 持出明細表
        CREATE TABLE IF NOT EXISTS checkout_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER NOT NULL,
            date TEXT NOT NULL,
            code TEXT NOT NULL,
            product_name TEXT NOT NULL,
            supply INTEGER DEFAULT 0,
            usage INTEGER DEFAULT 0,
            user_name TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (code) REFERENCES products(code)
        );

        -- 稟議書
        CREATE TABLE IF NOT EXISTS ringi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_date TEXT,
            status TEXT DEFAULT 'draft',
            approved_by TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        -- 稟議書明細
        CREATE TABLE IF NOT EXISTS ringi_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ringi_id INTEGER NOT NULL,
            item_no INTEGER NOT NULL,
            site TEXT DEFAULT '',
            product_name TEXT DEFAULT '',
            quantity INTEGER DEFAULT 0,
            unit_price INTEGER DEFAULT 0,
            amount INTEGER DEFAULT 0,
            is_new INTEGER DEFAULT 0,
            purpose TEXT DEFAULT '',
            requester TEXT DEFAULT '',
            approved INTEGER DEFAULT 0,
            search_url TEXT DEFAULT '',
            code TEXT DEFAULT '',
            FOREIGN KEY (ringi_id) REFERENCES ringi(id)
        );
    """)
    conn.commit()
    conn.close()


if __name__ == '__main__':
    init_db()
    print("データベースを初期化しました。")
