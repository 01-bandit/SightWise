import os
import sqlite3
from math import radians, cos, sin, asin, sqrt

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "islamabad_map.db")  # repo root/data

def haversine(lat1, lon1, lat2, lon2):
    R = 6371000  # Distance in meters
    dLat, dLon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dLat / 2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dLon / 2)**2
    return R * (2 * asin(sqrt(a)))

def get_offline_address(latitude, longitude):
    if not os.path.exists(DB_PATH):
        return f"Database file not found at {DB_PATH}"

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Search window around live GPS (~1.5 km)
    delta = 0.015 
    cursor.execute('''
        SELECT name, type, sector, lat, lon FROM elements
        WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?
    ''', (latitude - delta, latitude + delta, longitude - delta, longitude + delta))

    results = cursor.fetchall()
    conn.close()

    if not results:
        return f"Islamabad, Pakistan ({latitude:.4f}, {longitude:.4f})"

    candidates = []
    sector_candidates = []

    for name, p_type, sector, lat, lon in results:
        dist = haversine(latitude, longitude, lat, lon)
        candidates.append((name, p_type, sector, dist))
        
        # Track nearest explicit sector boundary or tagged sector name
        if "sector" in str(p_type).lower() or (sector and sector.lower() != "islamabad"):
            sec_name = sector if sector and sector.lower() != "islamabad" else name
            sector_candidates.append((sec_name, dist))

    # Find closest named road or feature
    candidates.sort(key=lambda x: x[3])
    roads = [c for c in candidates if "road" in str(c[1]).lower() or "highway" in str(c[1]).lower()]
    closest_road = roads[0] if roads else candidates[0]

    name, p_type, db_sector, dist = closest_road
    dist_int = int(dist)

    # Resolve sector name from spatial database query
    final_sector = None
    if sector_candidates:
        sector_candidates.sort(key=lambda x: x[1])
        final_sector = sector_candidates[0][0]
    elif db_sector and db_sector.lower() != "islamabad":
        final_sector = db_sector

    sector_str = f", Sector {final_sector}" if final_sector else ""
    return f"Near {name}{sector_str}, Islamabad (approx {dist_int}m away)"