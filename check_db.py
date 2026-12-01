import sqlite3

conn = sqlite3.connect("share_and_reuse.db")
cursor = conn.cursor()

cursor.execute("""
    SELECT id, donor_id, title, category, status
    FROM donations
    ORDER BY id;
""")

print("\n--- OLD SQLITE DONATIONS ---\n")

for row in cursor.fetchall():
    print(row)

conn.close()