#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
データベースマイグレーションスクリプト

既存のデータベースを保持したまま、新しいバージョンのスキーマにアップグレードします。
使用方法: python migrate_database.py
"""

import sqlite3
import os
from datetime import datetime

DATABASE_PATH = 'database.db'

def backup_database():
    """データベースのバックアップを作成"""
    if not os.path.exists(DATABASE_PATH):
        print(f"エラー: {DATABASE_PATH} が見つかりません")
        return False

    backup_name = f'database_backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}.db'

    try:
        # ファイルをコピー
        import shutil
        shutil.copy2(DATABASE_PATH, backup_name)
        print(f"✓ バックアップ作成: {backup_name}")
        return True
    except Exception as e:
        print(f"エラー: バックアップ作成失敗 - {e}")
        return False


def column_exists(cursor, table_name, column_name):
    """テーブルに指定のカラムが存在するかチェック"""
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = [row[1] for row in cursor.fetchall()]
    return column_name in columns


def table_exists(cursor, table_name):
    """テーブルが存在するかチェック"""
    cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name=?
    """, (table_name,))
    return cursor.fetchone() is not None


def migrate_database():
    """データベースをマイグレート"""
    print("\n=== データベースマイグレーション開始 ===\n")

    # バックアップ作成
    if not backup_database():
        return False

    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()

    try:
        # 1. tasksテーブルにprogressカラムを追加（存在しない場合）
        if table_exists(c, 'tasks'):
            if not column_exists(c, 'tasks', 'progress'):
                print("tasksテーブルにprogressカラムを追加中...")
                c.execute('ALTER TABLE tasks ADD COLUMN progress INTEGER DEFAULT 0')
                # 既存のstatusから値を推測（もしstatusが数値なら使用）
                print("  - 既存タスクのprogressを0に初期化")
                conn.commit()
                print("✓ progressカラム追加完了")
            else:
                print("✓ progressカラムは既に存在します")
        else:
            print("⚠ tasksテーブルが存在しません")

        # 2. task_attachmentsテーブルを作成（存在しない場合）
        if not table_exists(c, 'task_attachments'):
            print("\ntask_attachmentsテーブルを作成中...")
            c.execute('''
                CREATE TABLE task_attachments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    filepath TEXT NOT NULL,
                    file_type TEXT,
                    uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
                )
            ''')
            conn.commit()
            print("✓ task_attachmentsテーブル作成完了")
        else:
            print("\n✓ task_attachmentsテーブルは既に存在します")

        # 3. member_messagesテーブルを作成（存在しない場合）
        if not table_exists(c, 'member_messages'):
            print("\nmember_messagesテーブルを作成中...")
            c.execute('''
                CREATE TABLE member_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    team_id INTEGER NOT NULL,
                    user_id TEXT NOT NULL,
                    user_name TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE CASCADE,
                    FOREIGN KEY (user_id) REFERENCES users(login_id) ON DELETE CASCADE
                )
            ''')
            conn.commit()
            print("✓ member_messagesテーブル作成完了")
        else:
            print("\n✓ member_messagesテーブルは既に存在します")

        # 4. milestonesテーブルを作成（存在しない場合）
        if not table_exists(c, 'milestones'):
            print("\nmilestonesテーブルを作成中...")
            c.execute('''
                CREATE TABLE milestones (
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
                )
            ''')
            conn.commit()
            print("✓ milestonesテーブル作成完了")
        else:
            print("\n✓ milestonesテーブルは既に存在します")

        # 5. データ整合性チェック
        print("\n=== データ整合性チェック ===")

        # テーブルのレコード数を表示
        tables = ['teams', 'users', 'categories', 'tasks', 'task_attachments', 'member_messages', 'milestones']
        for table in tables:
            if table_exists(c, table):
                c.execute(f"SELECT COUNT(*) FROM {table}")
                count = c.fetchone()[0]
                print(f"  {table}: {count}件")

        print("\n=== マイグレーション完了 ===")
        print(f"✓ データベースのアップグレードが完了しました")
        print(f"✓ バックアップファイルは削除せずに保管してください")

        return True

    except Exception as e:
        print(f"\n✗ エラーが発生しました: {e}")
        print("バックアップから復元してください")
        conn.rollback()
        return False

    finally:
        conn.close()


if __name__ == '__main__':
    print("""
╔════════════════════════════════════════════════════╗
║     TAPデータベース マイグレーションツール        ║
╚════════════════════════════════════════════════════╝

このスクリプトは既存のデータベースを新しいバージョンに
アップグレードします。データは保持されます。

実行前に必ずデータベースのバックアップが作成されます。
    """)

    response = input("続行しますか？ (y/n): ")

    if response.lower() == 'y':
        success = migrate_database()
        if success:
            print("\n✓ マイグレーション成功")
            exit(0)
        else:
            print("\n✗ マイグレーション失敗")
            exit(1)
    else:
        print("キャンセルされました")
        exit(0)
