# Gunicorn設定ファイル

# バインドアドレス（nginxからのアクセスのみ受け付ける）
bind = "127.0.0.1:8000"

# ワーカー数（CPUコア数 * 2 + 1 が推奨）
workers = 4

# ワーカークラス
worker_class = "sync"

# タイムアウト（秒）
timeout = 120

# ログファイル
accesslog = "logs/access.log"
errorlog = "logs/error.log"
loglevel = "info"

# プロセス名
proc_name = "tap-flask-app"

# デーモン化しない（systemdで管理）
daemon = False
