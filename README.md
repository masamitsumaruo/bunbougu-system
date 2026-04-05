# 文房具管理・発注システム

建設会社の事務用品管理から発注までを一元管理するWebアプリです。

## 機能

| 機能 | 説明 |
|---|---|
| 商品一覧 | 商品の登録・編集・削除 |
| 持出明細 | 使用記録の入力（在庫自動更新） |
| 在庫チェック | 在庫状況の確認・発注基準数の設定 |
| 稟議書 | 購入申請書の作成・承認・PDF/CSV出力 |
| URL検索 | 購入先サイトのURLを自動取得 |

## 業務フロー

```
持出記録 → 在庫自動更新 → 在庫不足検知
  ↓
稟議書作成（在庫不足商品を自動抽出 / 手動作成も可）
  ↓
URL検索（DuckDuckGo経由で購入先ページを取得）
  ↓
単価入力 → 稟議書承認
  ↓
在庫チェック表に数量反映 + PDF出力 + CSV出力
```

## ローカル起動

### 方法1: start.bat をダブルクリック（Windows）

```
start.bat
```

自動で依存パッケージをインストールし、http://localhost:5000 でブラウザが開きます。

### 方法2: 手動起動

```bash
pip install -r requirements.txt
python -c "from database import init_db; init_db()"
python import_excel.py   # Excelデータをインポート（初回のみ）
python app.py
```

## 外部公開（社内共有用）

Cloudflare Tunnel を使って一時的なURLを発行できます：

```bash
pip install flask-cloudflared
python app_public.py
```

起動後に表示される `https://xxxxx.trycloudflare.com` のURLを共有してください。

## デプロイ（Render.com）

インターネット上に常時公開する場合は Render.com を使用します。

### 手順

1. GitHubにこのフォルダをプッシュ
2. [Render.com](https://render.com) にサインアップ
3. 「New → Web Service」→ GitHubリポジトリを選択
4. 設定は自動で読み込まれます（render.yaml）
5. 「Create Web Service」をクリック

> **注意**: データベースは Render の Disk に保存されます。  
> 無料プランではサービスが15分アイドルでスリープします。

### 環境変数

| 変数名 | 説明 |
|---|---|
| `SECRET_KEY` | セッション暗号化キー（Renderが自動生成） |

## ファイル構成

```
bunbougu-system/
├── app.py              # メインアプリ（Flask）
├── database.py         # DB設定・スキーマ
├── pdf_generator.py    # PDF生成（ReportLab）
├── price_search.py     # URL検索（DuckDuckGo）
├── import_excel.py     # Excelデータインポート
├── templates/          # HTMLテンプレート
├── static/             # 静的ファイル
├── data/               # SQLiteデータベース（.gitignore済み）
├── Dockerfile          # Docker設定
├── render.yaml         # Render.comデプロイ設定
└── requirements.txt    # Pythonパッケージ
```
