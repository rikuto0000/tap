import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

for row in c.execute('SELECT * FROM users'):
    print(row)

conn.close()
