import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

# task_attachments table creation
try:
    c.execute('''
        CREATE TABLE IF NOT EXISTS task_attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            file_type TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
        )
    ''')
    conn.commit()
    print("task_attachments table created successfully")
except sqlite3.Error as e:
    print(f"Error: {e}")

conn.close()
