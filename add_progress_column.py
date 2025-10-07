import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

# progressカラムを追加（0-100の整数、デフォルトは0）
try:
    c.execute("ALTER TABLE tasks ADD COLUMN progress INTEGER DEFAULT 0")
    conn.commit()
    print("progress column added successfully")
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e):
        print("progress column already exists")
    else:
        print(f"Error: {e}")

conn.close()
