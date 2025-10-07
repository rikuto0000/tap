import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

# member_messages table creation
try:
    c.execute('''
        CREATE TABLE IF NOT EXISTS member_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_id INTEGER NOT NULL,
            user_id TEXT NOT NULL,
            user_name TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (team_id) REFERENCES teams(id),
            FOREIGN KEY (user_id) REFERENCES users(login_id)
        )
    ''')
    conn.commit()
    print("member_messages table created successfully")
except sqlite3.Error as e:
    print(f"Error: {e}")

conn.close()
