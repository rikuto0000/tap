import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

# milestones table creation
try:
    c.execute('''
        CREATE TABLE IF NOT EXISTS milestones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            progress INTEGER DEFAULT 0,
            color TEXT DEFAULT '#4f46e5',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (team_id) REFERENCES teams(id)
        )
    ''')
    conn.commit()
    print("milestones table created successfully")
except sqlite3.Error as e:
    print(f"Error: {e}")

conn.close()
