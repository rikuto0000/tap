from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
from collections import defaultdict
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)

# 環境変数から設定を読み込む（本番環境用）
app.secret_key = os.environ.get('SECRET_KEY', 'your_secret_key')

# 本番環境判定
IS_PRODUCTION = os.environ.get('FLASK_ENV') == 'production'

# セッションの有効期限設定（30日間）
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)
app.config['SESSION_COOKIE_SECURE'] = IS_PRODUCTION  # HTTPSを使用する場合はTrue
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# ファイルアップロード設定
UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'zip'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max

# アップロードフォルダが存在しない場合は作成
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


def get_db_connection():
    return sqlite3.connect('database.db')


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'login_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def init_db():
    with get_db_connection() as conn:
        c = conn.cursor()

        c.executescript('''
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                notice TEXT
            );

            CREATE TABLE IF NOT EXISTS users (
                login_id TEXT PRIMARY KEY,
                uid TEXT,
                password TEXT,
                team_id INTEGER,
                is_leader INTEGER DEFAULT 0,
                FOREIGN KEY (team_id) REFERENCES teams(id)
            );

            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_id INTEGER,
                name TEXT,
                purpose TEXT,
                FOREIGN KEY (team_id) REFERENCES teams(id)
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER,
                owner_id TEXT,
                title TEXT,
                detail TEXT,
                deadline TEXT,
                status TEXT,
                priority INTEGER,
                is_today INTEGER DEFAULT 0,
                progress INTEGER DEFAULT 0,
                created_at TEXT,
                FOREIGN KEY (category_id) REFERENCES categories(id),
                FOREIGN KEY (owner_id) REFERENCES users(login_id)
            );

            CREATE TABLE IF NOT EXISTS task_attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                filepath TEXT NOT NULL,
                file_type TEXT,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS member_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(login_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                start_date TEXT,
                end_date TEXT,
                progress INTEGER DEFAULT 0,
                color TEXT DEFAULT '#4CAF50',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE CASCADE
            );
        ''')


@app.route('/', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        login_id = request.form['uid']
        pw = request.form['password']

        with get_db_connection() as conn:
            c = conn.cursor()
            c.execute('''
                SELECT users.uid, users.password, users.team_id, users.is_leader, teams.name
                FROM users
                LEFT JOIN teams ON users.team_id = teams.id
                WHERE users.login_id = ? AND users.password = ?
            ''', (login_id, pw))
            user = c.fetchone()

        if user:
            session.permanent = True  # セッションを永続化
            session.update({
                'login_id': login_id,
                'uid': user[0],
                'team_id': user[2],
                'is_leader': user[3],
                'team_name': user[4]
            })
            return redirect(url_for('home'))
        else:
            error = "ログインIDまたはパスワードが違います。"

    return render_template('login.html', error=error)


@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT id, name FROM teams")
        teams = c.fetchall()

        if request.method == 'POST':
            login_id = request.form['login_id']
            uid = request.form['uid']
            password = request.form['password']
            is_leader = 1 if 'is_leader' in request.form else 0

            team_choice = request.form.get('team_choice')
            team_id = None

            if team_choice == 'new':
                new_team_name = request.form.get('new_team_name')
                if not new_team_name:
                    error = "チーム名を入力してください。"
                else:
                    try:
                        c.execute("INSERT INTO teams (name) VALUES (?)", (new_team_name,))
                        conn.commit()
                        team_id = c.lastrowid
                    except sqlite3.IntegrityError:
                        error = "このチーム名はすでに使われています。"
            elif team_choice == 'existing':
                team_id = request.form.get('existing_team_id')

            if not error:
                try:
                    c.execute('''
                        INSERT INTO users (login_id, uid, password, team_id, is_leader)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (login_id, uid, password, team_id, is_leader))
                    conn.commit()
                    return redirect(url_for('login'))
                except sqlite3.IntegrityError:
                    error = "このログインIDはすでに登録されています。"

    return render_template('register.html', error=error, teams=teams)


@app.route('/home')
@login_required
def home():
    with get_db_connection() as conn:
        c = conn.cursor()

        # リーダーからの連絡を取得
        c.execute("SELECT notice FROM teams WHERE id = ?", (session['team_id'],))
        row = c.fetchone()
        notice = row[0] if row else ""

        # メンバーからのメッセージを取得（新しい順）
        c.execute('''
            SELECT id, user_name, message, created_at
            FROM member_messages
            WHERE team_id = ?
            ORDER BY created_at DESC
            LIMIT 10
        ''', (session['team_id'],))
        member_messages = c.fetchall()

    return render_template("home.html",
                           uid=session['uid'],
                           team_name=session['team_name'],
                           is_leader=session.get('is_leader', 0),
                           notice=notice,
                           member_messages=member_messages)


@app.route('/team-admin', methods=['GET', 'POST'])
@login_required
def team_admin():
    if not session.get('is_leader'):
        return redirect(url_for('home'))

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT id, name, purpose FROM categories WHERE team_id = ?", (session['team_id'],))
        categories = c.fetchall()

        c.execute("SELECT notice FROM teams WHERE id = ?", (session['team_id'],))
        notice_row = c.fetchone()
        notice = notice_row[0] if notice_row else ""

    return render_template("team_admin.html",
                           categories=categories,
                           notice=notice,
                           team_name=session['team_name'])


@app.route('/team-admin/add-category', methods=['POST'])
@login_required
def add_category():
    if not session.get('is_leader'):
        return redirect(url_for('home'))

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute("INSERT INTO categories (team_id, name, purpose) VALUES (?, ?, ?)",
                  (session['team_id'], request.form['category_name'], request.form['category_purpose']))
        conn.commit()

    return redirect(url_for('team_admin'))


@app.route('/team-admin/edit-category', methods=['POST'])
@login_required
def edit_category():
    if not session.get('is_leader'):
        return redirect(url_for('home'))

    category_id = request.form['category_id']
    category_name = request.form['category_name']
    category_purpose = request.form['category_purpose']

    with get_db_connection() as conn:
        c = conn.cursor()
        # チームのカテゴリかどうか確認
        c.execute("SELECT team_id FROM categories WHERE id = ?", (category_id,))
        result = c.fetchone()

        if result and result[0] == session['team_id']:
            c.execute("UPDATE categories SET name = ?, purpose = ? WHERE id = ?",
                      (category_name, category_purpose, category_id))
            conn.commit()

    return redirect(url_for('team_admin'))


@app.route('/team-admin/delete-category', methods=['POST'])
@login_required
def delete_category():
    if not session.get('is_leader'):
        return {'success': False, 'error': '権限がありません'}, 403

    data = request.get_json()
    category_id = data.get('category_id')

    with get_db_connection() as conn:
        c = conn.cursor()

        # チームのカテゴリかどうか確認
        c.execute("SELECT team_id FROM categories WHERE id = ?", (category_id,))
        result = c.fetchone()

        if not result or result[0] != session['team_id']:
            return {'success': False, 'error': '権限がありません'}

        # このカテゴリに紐づくタスクを削除
        c.execute("DELETE FROM tasks WHERE category_id = ?", (category_id,))

        # カテゴリを削除
        c.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        conn.commit()

    return {'success': True}


@app.route('/team-admin/update-notice', methods=['POST'])
@login_required
def update_notice():
    if not session.get('is_leader'):
        return redirect(url_for('home'))

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute("UPDATE teams SET notice = ? WHERE id = ?", (request.form['notice'], session['team_id']))
        conn.commit()

    return redirect(url_for('team_admin'))


@app.route('/personal-tasks', methods=['GET', 'POST'])
@login_required
def personal_tasks():
    with get_db_connection() as conn:
        c = conn.cursor()

        if request.method == 'POST':
            task = (
                request.form['category_id'],
                session['login_id'],
                request.form['title'],
                request.form['detail'],
                request.form['deadline'],
                request.form.get('priority', 1),
                1 if request.form.get('is_today') == 'on' else 0,
                request.form.get('progress', 0),
                datetime.now().strftime("%Y-%m-%d %H:%M")
            )
            c.execute('''
                INSERT INTO tasks (category_id, owner_id, title, detail, deadline,
                                   priority, is_today, progress, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', task)
            conn.commit()

            return redirect(url_for('personal_tasks'))

        # カテゴリリスト
        c.execute("SELECT id, name FROM categories WHERE team_id = ?", (session['team_id'],))
        categories = c.fetchall()

        # タスク取得
        c.execute('''
            SELECT tasks.id, categories.name AS category_name, tasks.title, tasks.detail,
                   tasks.deadline, tasks.priority, tasks.is_today, tasks.progress
            FROM tasks
            JOIN categories ON tasks.category_id = categories.id
            WHERE tasks.owner_id = ?
            ORDER BY categories.name, tasks.created_at DESC
        ''', (session['login_id'],))
        task_rows = c.fetchall()

        # カテゴリ名でグループ化
        grouped_tasks = defaultdict(list)
        for task in task_rows:
            grouped_tasks[task[1]].append(task)

    return render_template('personal_tasks.html',
                           categories=categories,
                           grouped_tasks=grouped_tasks,
                           uid=session['uid'])


@app.route('/update-is-today', methods=['POST'])
@login_required
def update_is_today():
    data = request.get_json()
    task_id = data.get('task_id')
    is_today = data.get('is_today')

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            UPDATE tasks SET is_today = ?
            WHERE id = ? AND owner_id = ?
        ''', (is_today, task_id, session['login_id']))
        conn.commit()

    return {'success': True}


@app.route('/task-update', methods=['POST'])
@login_required
def task_update():
    data = request.get_json()
    task_id = data.get('task_id')
    title = data.get('title')
    detail = data.get('detail')
    deadline = data.get('deadline')
    priority = data.get('priority')
    is_today = data.get('is_today')
    progress = data.get('progress', 0)

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            UPDATE tasks
            SET title = ?, detail = ?, deadline = ?, priority = ?, is_today = ?, progress = ?
            WHERE id = ? AND owner_id = ?
        ''', (title, detail, deadline, priority, is_today, progress, task_id, session['login_id']))
        conn.commit()

    return {'success': True}

@app.route('/task/<int:task_id>/edit', methods=['GET'])
@login_required
def task_edit_page(task_id):
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            SELECT id, title, detail, deadline, priority, is_today, progress, created_at
            FROM tasks
            WHERE id = ? AND owner_id = ?
        ''', (task_id, session['login_id']))
        task = c.fetchone()

        # 添付ファイル取得
        c.execute('''
            SELECT id, filename, filepath, file_type, created_at
            FROM task_attachments
            WHERE task_id = ?
            ORDER BY created_at DESC
        ''', (task_id,))
        attachments = c.fetchall()

    if not task:
        return "Not Found", 404
    return render_template("task_edit.html", task=task, attachments=attachments)

@app.route('/task-delete', methods=['POST'])
@login_required
def task_delete():
    data = request.get_json()
    task_id = data.get('task_id')

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('DELETE FROM tasks WHERE id = ? AND owner_id = ?', (task_id, session['login_id']))
        conn.commit()

    return {'success': True}


@app.route('/team-tasks')
@login_required
def team_tasks():
    team_name = session['team_name']
    filter_uid = request.args.get('filter_uid')  # フィルタされたユーザーID（任意）
    sort_by = request.args.get('sort_by', 'default')  # default, priority_asc, priority_desc

    with get_db_connection() as conn:
        c = conn.cursor()

        # タスク取得クエリ（必要に応じてユーザーフィルタ）
        base_query = '''
            SELECT tasks.id, users.uid, categories.name, tasks.title,
                   tasks.detail, tasks.deadline, tasks.priority,
                   tasks.is_today, tasks.progress
            FROM tasks
            JOIN users ON tasks.owner_id = users.login_id
            JOIN categories ON tasks.category_id = categories.id
            WHERE users.team_id = ?
        '''
        params = [session['team_id']]

        if filter_uid:
            base_query += ' AND users.login_id = ?'
            params.append(filter_uid)

        # ソート順を設定
        if sort_by == 'priority_asc':
            base_query += ' ORDER BY tasks.priority ASC, tasks.created_at DESC'
        elif sort_by == 'priority_desc':
            base_query += ' ORDER BY tasks.priority DESC, tasks.created_at DESC'
        else:  # default
            base_query += ' ORDER BY categories.name ASC, tasks.created_at DESC'

        c.execute(base_query, params)
        raw_tasks = c.fetchall()

        # 大分類カテゴリごとにグループ化
        grouped_tasks = defaultdict(list)
        for task in raw_tasks:
            grouped_tasks[task[2]].append(task)  # task[2] = category_name

        # チームメンバー一覧取得
        c.execute('SELECT login_id, uid FROM users WHERE team_id = ?', (session['team_id'],))
        team_members = [{'login_id': row[0], 'uid': row[1]} for row in c.fetchall()]

    return render_template(
        "team_tasks.html",
        team_name=team_name,
        grouped_tasks=grouped_tasks,
        team_members=team_members,
        current_sort=sort_by,
        current_filter=filter_uid or ''
    )


@app.route('/view-member/<login_id>')
@login_required
def view_member_tasks(login_id):
    # ログインしているチームと同じチームかを確認する処理も必要かも
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            SELECT uid FROM tasks WHERE owner_id = ?
        ''', (login_id,))
        user_row = c.fetchone()
        if not user_row:
            return "ユーザーが存在しません", 404

        user_name = user_row[0]

        c.execute('''
            SELECT categories.name AS category_name, tasks.title, tasks.detail, tasks.status,
                tasks.deadline, tasks.priority, tasks.is_today
            FROM tasks
            JOIN categories ON tasks.category_id = categories.id
            WHERE tasks.owner_id = ?
            ORDER BY categories.name, tasks.created_at DESC
        ''', (login_id,))
        task_rows = c.fetchall()

        grouped_tasks = defaultdict(list)
        for task in task_rows:
            category = task[0]  # category_name
            grouped_tasks[category].append(task)

    return render_template('readonly_tasks.html', grouped_tasks=grouped_tasks, user_name=user_name)

@app.route('/task/<int:task_id>/readonly', methods=['GET'])
@login_required
def readonly_task(task_id):
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            SELECT tasks.id, users.uid, categories.name, tasks.title,
                   tasks.detail, tasks.deadline, tasks.priority,
                   tasks.is_today, tasks.progress
            FROM tasks
            JOIN users ON tasks.owner_id = users.login_id
            JOIN categories ON tasks.category_id = categories.id
            WHERE tasks.id = ?
        ''', (task_id,))
        task = c.fetchone()

        # 添付ファイル取得
        c.execute('''
            SELECT id, filename, filepath, file_type, created_at
            FROM task_attachments
            WHERE task_id = ?
            ORDER BY created_at DESC
        ''', (task_id,))
        attachments = c.fetchall()

    if not task:
        return "タスクが見つかりません", 404

    return render_template('readonly_task_popup.html', task=task, attachments=attachments)



@app.route('/account-settings', methods=['GET'])
@login_required
def account_settings():
    success = request.args.get('success')
    error = request.args.get('error')

    return render_template('account_settings.html',
                           current_login_id=session['login_id'],
                           uid=session['uid'],
                           team_name=session.get('team_name', '未所属'),
                           is_leader=session.get('is_leader', 0),
                           success=success,
                           error=error)


@app.route('/account-settings/update-login-id', methods=['POST'])
@login_required
def update_login_id():
    new_login_id = request.form['new_login_id']
    password = request.form['password']

    with get_db_connection() as conn:
        c = conn.cursor()

        # パスワード確認
        c.execute('SELECT password FROM users WHERE login_id = ?', (session['login_id'],))
        user = c.fetchone()

        if not user or user[0] != password:
            return redirect(url_for('account_settings', error='パスワードが正しくありません'))

        # 新しいlogin_idが既に使用されていないか確認
        c.execute('SELECT login_id FROM users WHERE login_id = ?', (new_login_id,))
        existing = c.fetchone()

        if existing:
            return redirect(url_for('account_settings', error='このログインIDは既に使用されています'))

        # login_id更新
        c.execute('UPDATE users SET login_id = ? WHERE login_id = ?',
                  (new_login_id, session['login_id']))
        conn.commit()

        # セッション更新
        session['login_id'] = new_login_id

    return redirect(url_for('account_settings', success='ログインIDを変更しました'))


@app.route('/milestones')
@login_required
def milestones():
    filter_uid = request.args.get('filter_uid', '')

    with get_db_connection() as conn:
        c = conn.cursor()

        # チームメンバー一覧を取得
        c.execute('SELECT login_id, uid FROM users WHERE team_id = ?', (session['team_id'],))
        team_members = c.fetchall()

        # チームの全タスクを取得（created_atを開始日として使用）
        if filter_uid:
            c.execute('''
                SELECT
                    t.id,
                    t.title,
                    t.detail,
                    t.created_at as start_date,
                    t.deadline as end_date,
                    t.progress,
                    u.uid as owner_name,
                    c.name as category_name
                FROM tasks t
                JOIN users u ON t.owner_id = u.login_id
                JOIN categories c ON t.category_id = c.id
                WHERE u.team_id = ? AND u.login_id = ?
                ORDER BY c.name ASC, t.created_at ASC
            ''', (session['team_id'], filter_uid))
        else:
            c.execute('''
                SELECT
                    t.id,
                    t.title,
                    t.detail,
                    t.created_at as start_date,
                    t.deadline as end_date,
                    t.progress,
                    u.uid as owner_name,
                    c.name as category_name
                FROM tasks t
                JOIN users u ON t.owner_id = u.login_id
                JOIN categories c ON t.category_id = c.id
                WHERE u.team_id = ?
                ORDER BY c.name ASC, t.created_at ASC
            ''', (session['team_id'],))
        tasks_list = c.fetchall()

    return render_template('milestones.html',
                         tasks=tasks_list,
                         team_members=team_members,
                         current_filter=filter_uid)


@app.route('/milestones/add', methods=['POST'])
@login_required
def add_milestone():
    title = request.form['title']
    description = request.form.get('description', '')
    start_date = request.form['start_date']
    end_date = request.form['end_date']
    progress = request.form.get('progress', 0)
    color = request.form.get('color', '#4f46e5')

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            INSERT INTO milestones (team_id, title, description, start_date, end_date, progress, color)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (session['team_id'], title, description, start_date, end_date, progress, color))
        conn.commit()

    return redirect(url_for('milestones'))


@app.route('/milestones/update', methods=['POST'])
@login_required
def update_milestone():
    data = request.get_json()
    milestone_id = data.get('milestone_id')
    title = data.get('title')
    description = data.get('description')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    progress = data.get('progress', 0)
    color = data.get('color', '#4f46e5')

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            UPDATE milestones
            SET title = ?, description = ?, start_date = ?, end_date = ?, progress = ?, color = ?
            WHERE id = ? AND team_id = ?
        ''', (title, description, start_date, end_date, progress, color, milestone_id, session['team_id']))
        conn.commit()

    return {'success': True}


@app.route('/milestones/delete', methods=['POST'])
@login_required
def delete_milestone():
    data = request.get_json()
    milestone_id = data.get('milestone_id')

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('DELETE FROM milestones WHERE id = ? AND team_id = ?',
                  (milestone_id, session['team_id']))
        conn.commit()

    return {'success': True}


@app.route('/task/<int:task_id>/upload', methods=['POST'])
@login_required
def upload_file(task_id):
    # タスクの所有者確認
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT id FROM tasks WHERE id = ? AND owner_id = ?', (task_id, session['login_id']))
        if not c.fetchone():
            return {'success': False, 'error': 'Not authorized'}, 403

    if 'file' not in request.files:
        return {'success': False, 'error': 'No file'}, 400

    file = request.files['file']
    if file.filename == '':
        return {'success': False, 'error': 'No filename'}, 400

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        # ユニークなファイル名を生成
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        unique_filename = f"{task_id}_{timestamp}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)

        file.save(filepath)

        # データベースに記録
        file_type = filename.rsplit('.', 1)[1].lower() if '.' in filename else 'unknown'
        with get_db_connection() as conn:
            c = conn.cursor()
            c.execute('''
                INSERT INTO task_attachments (task_id, filename, filepath, file_type)
                VALUES (?, ?, ?, ?)
            ''', (task_id, filename, filepath, file_type))
            conn.commit()

        return {'success': True, 'filename': filename, 'filepath': unique_filename}

    return {'success': False, 'error': 'Invalid file type'}, 400


@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/task/attachment/<int:attachment_id>/delete', methods=['POST'])
@login_required
def delete_attachment(attachment_id):
    with get_db_connection() as conn:
        c = conn.cursor()

        # 添付ファイルの情報とタスクの所有者確認
        c.execute('''
            SELECT ta.filepath, t.owner_id
            FROM task_attachments ta
            JOIN tasks t ON ta.task_id = t.id
            WHERE ta.id = ?
        ''', (attachment_id,))
        result = c.fetchone()

        if not result:
            return {'success': False, 'error': 'Not found'}, 404

        filepath, owner_id = result
        if owner_id != session['login_id']:
            return {'success': False, 'error': 'Not authorized'}, 403

        # ファイル削除
        if os.path.exists(filepath):
            os.remove(filepath)

        # データベースから削除
        c.execute('DELETE FROM task_attachments WHERE id = ?', (attachment_id,))
        conn.commit()

    return {'success': True}


@app.route('/member-message/add', methods=['POST'])
@login_required
def add_member_message():
    message = request.form.get('message')

    if not message:
        return redirect(url_for('home'))

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''
            INSERT INTO member_messages (team_id, user_id, user_name, message)
            VALUES (?, ?, ?, ?)
        ''', (session['team_id'], session['login_id'], session['uid'], message))
        conn.commit()

    return redirect(url_for('home'))


@app.route('/member-message/delete', methods=['POST'])
@login_required
def delete_member_message():
    data = request.get_json()
    message_id = data.get('message_id')

    with get_db_connection() as conn:
        c = conn.cursor()

        # 自分のメッセージまたはリーダーのみ削除可能
        if session.get('is_leader'):
            c.execute('DELETE FROM member_messages WHERE id = ? AND team_id = ?',
                      (message_id, session['team_id']))
        else:
            c.execute('DELETE FROM member_messages WHERE id = ? AND user_id = ?',
                      (message_id, session['login_id']))

        conn.commit()

    return {'success': True}


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
