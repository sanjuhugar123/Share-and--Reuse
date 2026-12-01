import shutil
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SOURCE = os.path.join(BASE_DIR, "share_and_reuse.db")
BACKUP = os.path.join(BASE_DIR, "share_and_reuse_backup.db")

if not os.path.exists(SOURCE):
    raise Exception("Original database not found!")

if os.path.getsize(SOURCE) == 0:
    raise Exception("Original database is empty!")

shutil.copy2(SOURCE, BACKUP)

print("Backup created successfully!")
print("Backup size:", os.path.getsize(BACKUP), "bytes")