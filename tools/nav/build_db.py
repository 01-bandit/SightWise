import os
import sqlite3
import osmium

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # repo root (this file is in tools/nav/)
DATA_DIR = os.path.join(BASE_DIR, "data")
PBF_FILE = os.path.join(DATA_DIR, "pakistan-latest.osm.pbf")
DB_FILE = os.path.join(DATA_DIR, "islamabad_map.db")

if os.path.exists(DB_FILE):
    os.remove(DB_FILE)

conn = sqlite3.connect(DB_FILE)
cursor = conn.cursor()

cursor.execute('''
    CREATE TABLE IF NOT EXISTS elements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        type TEXT,
        sector TEXT,
        lat REAL,
        lon REAL
    )
''')

class FullIslamabadExtractor(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.count = 0

    def node(self, n):
        name = n.tags.get('name') or n.tags.get('addr:street')
        sector = n.tags.get('addr:suburb') or n.tags.get('addr:district') or n.tags.get('isin')
        
        if name and (33.5 <= n.location.lat <= 33.8) and (72.7 <= n.location.lon <= 73.3):
            cursor.execute(
                "INSERT INTO elements (name, type, sector, lat, lon) VALUES (?, ?, ?, ?, ?)",
                (name, n.tags.get('highway', 'poi'), sector or "Islamabad", n.location.lat, n.location.lon)
            )
            self.count += 1

    def way(self, w):
        name = w.tags.get('name') or w.tags.get('ref')
        highway = w.tags.get('highway')
        sector = w.tags.get('addr:suburb') or w.tags.get('isin') or w.tags.get('addr:sector')
        
        # Check if way is a sector boundary, suburb, or residential area
        is_sector = w.tags.get('boundary') == 'administrative' or w.tags.get('place') in ['suburb', 'neighbourhood']
        
        if (name or sector) and len(w.nodes) > 0:
            mid_node = w.nodes[len(w.nodes) // 2]
            if mid_node.location.valid():
                lat, lon = mid_node.location.lat, mid_node.location.lon
                if (33.5 <= lat <= 33.8) and (72.7 <= lon <= 73.3):
                    elem_type = "sector_boundary" if is_sector else f"road_{highway}" if highway else "poi"
                    elem_name = name or sector
                    cursor.execute(
                        "INSERT INTO elements (name, type, sector, lat, lon) VALUES (?, ?, ?, ?, ?)",
                        (elem_name, elem_type, sector or elem_name, lat, lon)
                    )
                    self.count += 1

print("Extracting ALL sectors, streets, and landmarks into SQLite...")
handler = FullIslamabadExtractor()
handler.apply_file(PBF_FILE, locations=True)

conn.commit()
conn.close()
print(f"Done! Extracted {handler.count} features into {DB_FILE}")