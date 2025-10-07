# TAPアプリケーション 本番環境デプロイ手順

## 🚀 デプロイ方法

### 方法1: Linux/Ubuntu サーバー (推奨)

#### 1. サーバーの準備
```bash
# パッケージ更新
sudo apt update && sudo apt upgrade -y

# Python3とpipのインストール
sudo apt install python3 python3-pip python3-venv nginx -y
```

#### 2. アプリケーションのセットアップ
```bash
# プロジェクトディレクトリに移動
cd /var/www/tap-main

# 仮想環境の作成
python3 -m venv venv
source venv/bin/activate

# 依存パッケージのインストール
pip install -r requirements.txt

# 環境変数ファイルの作成
cp .env.example .env
nano .env  # SECRET_KEYを強力なランダム文字列に変更
```

#### 3. SECRET_KEYの生成
```bash
# Pythonで強力なシークレットキーを生成
python3 -c 'import secrets; print(secrets.token_hex(32))'
# 出力された文字列を.envのSECRET_KEYに設定
```

#### 4. データベースの初期化
```bash
# データベースの初期化（初回のみ）
python3 -c "from app import init_db; init_db()"
```

#### 5. Gunicornの設定
```bash
# gunicorn_config.py を作成
nano gunicorn_config.py
```

`gunicorn_config.py` の内容:
```python
bind = "127.0.0.1:8000"
workers = 4
worker_class = "sync"
timeout = 120
accesslog = "logs/access.log"
errorlog = "logs/error.log"
loglevel = "info"
```

#### 6. systemdサービスの作成
```bash
sudo nano /etc/systemd/system/tap.service
```

`tap.service` の内容:
```ini
[Unit]
Description=TAP Flask Application
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/tap-main
Environment="PATH=/var/www/tap-main/venv/bin"
Environment="FLASK_ENV=production"
Environment="SECRET_KEY=ここに生成したシークレットキーを貼り付け"
ExecStart=/var/www/tap-main/venv/bin/gunicorn -c gunicorn_config.py app:app

[Install]
WantedBy=multi-user.target
```

#### 7. Nginxの設定
```bash
sudo nano /etc/nginx/sites-available/tap
```

`tap` の内容:
```nginx
server {
    listen 80;
    server_name your-domain.com;  # ドメイン名に変更

    # 静的ファイル
    location /static {
        alias /var/www/tap-main/static;
    }

    # アップロードファイル
    location /uploads {
        alias /var/www/tap-main/uploads;
    }

    # アプリケーション
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # ファイルアップロードサイズ制限
    client_max_body_size 20M;
}
```

```bash
# Nginxサイトを有効化
sudo ln -s /etc/nginx/sites-available/tap /etc/nginx/sites-enabled/
sudo nginx -t  # 設定テスト
sudo systemctl restart nginx
```

#### 8. HTTPSの設定 (Let's Encrypt)
```bash
# Certbotのインストール
sudo apt install certbot python3-certbot-nginx -y

# SSL証明書の取得と自動設定
sudo certbot --nginx -d your-domain.com
```

#### 9. サービスの起動
```bash
# ログディレクトリの作成
mkdir -p logs

# 権限設定
sudo chown -R www-data:www-data /var/www/tap-main

# サービスの起動と有効化
sudo systemctl start tap
sudo systemctl enable tap

# ステータス確認
sudo systemctl status tap
```

---

### 方法2: Docker (コンテナ化)

#### Dockerfileの作成
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# 依存パッケージのインストール
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリケーションファイルのコピー
COPY . .

# 環境変数
ENV FLASK_ENV=production

# ポート公開
EXPOSE 8000

# Gunicornで起動
CMD ["gunicorn", "-b", "0.0.0.0:8000", "-w", "4", "app:app"]
```

#### docker-compose.ymlの作成
```yaml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "8000:8000"
    volumes:
      - ./database.db:/app/database.db
      - ./uploads:/app/uploads
    environment:
      - FLASK_ENV=production
      - SECRET_KEY=${SECRET_KEY}
    restart: unless-stopped
```

#### 起動
```bash
# .envファイルを作成してSECRET_KEYを設定
echo "SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" > .env

# コンテナのビルドと起動
docker-compose up -d
```

---

## 🔒 セキュリティチェックリスト

- [ ] SECRET_KEYを強力なランダム文字列に変更
- [ ] HTTPSを有効化
- [ ] ファイアウォールの設定（80, 443ポートのみ開放）
- [ ] データベースファイルのバックアップ設定
- [ ] アップロードファイルのバックアップ設定
- [ ] ログローテーションの設定
- [ ] 定期的なセキュリティアップデート

## 📊 メンテナンス

### ログの確認
```bash
# アプリケーションログ
sudo journalctl -u tap -f

# Nginxログ
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### アプリケーションの再起動
```bash
sudo systemctl restart tap
```

### バックアップ
```bash
# データベースのバックアップ
cp database.db database_backup_$(date +%Y%m%d).db

# アップロードファイルのバックアップ
tar -czf uploads_backup_$(date +%Y%m%d).tar.gz uploads/
```

## 🌐 アクセス
本番環境デプロイ後、ブラウザで以下にアクセス:
- HTTP: http://your-domain.com
- HTTPS: https://your-domain.com

## トラブルシューティング

### アプリが起動しない
```bash
# ログを確認
sudo journalctl -u tap -n 50

# 手動起動でエラー確認
cd /var/www/tap-main
source venv/bin/activate
gunicorn -b 127.0.0.1:8000 app:app
```

### データベースエラー
```bash
# 権限確認
ls -la database.db

# 権限修正
sudo chown www-data:www-data database.db
```
