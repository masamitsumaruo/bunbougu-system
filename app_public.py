"""
公開URL付きで文房具管理システムを起動するスクリプト。
Cloudflare Tunnelを使用してインターネットからアクセス可能にする。
"""
from app import app
from database import init_db

try:
    from flask_cloudflared import run_with_cloudflared
    run_with_cloudflared(app)
    print("\n" + "=" * 50)
    print("  Cloudflareトンネルで公開URLを発行します")
    print("  起動後に表示されるURLを共有してください")
    print("=" * 50 + "\n")
except ImportError:
    print("flask-cloudflaredがインストールされていません。")
    print("pip install flask-cloudflared を実行してください。")

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000)
