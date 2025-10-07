import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

c.execute("ALTER TABLE tasks ADD COLUMN priority INTEGER DEFAULT 3")
c.execute("ALTER TABLE tasks ADD COLUMN is_today INTEGER DEFAULT 0")
c.execute("ALTER TABLE tasks ADD COLUMN is_scheduled INTEGER DEFAULT 0")

conn.commit()
conn.close()

print("追加完了！")
