import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

import bcrypt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("ECOSMART_DB_PATH", os.path.join(BASE_DIR, "ecosmart.db"))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def grade_from_gpa(gpa: float, count: int) -> str:
    if count == 0:
        return "Unrated"
    if gpa >= 9.5:
        return "A+"
    if gpa >= 8.5:
        return "A"
    if gpa >= 7.5:
        return "B+"
    if gpa >= 6.5:
        return "B"
    return "C"


def rank_from_points(grade_points: int, eco_points: int) -> str:
    total = grade_points + eco_points
    if total >= 250:
        return "Zero-Waste Champion | Planet Guardian"
    if total >= 120:
        return "Segregation Steward | Eco Hero"
    if total >= 40:
        return "Green Buddy | Active Sorter"
    return "Green Starter | Eco Explorer"


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                city TEXT DEFAULT 'New Delhi',
                eco_points INTEGER NOT NULL DEFAULT 0,
                total_grade_points INTEGER NOT NULL DEFAULT 0,
                eco_gpa REAL NOT NULL DEFAULT 0.0,
                current_grade TEXT NOT NULL DEFAULT 'Unrated',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS waste_scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                primary_label TEXT NOT NULL,
                confidence REAL NOT NULL,
                swm_stream TEXT NOT NULL,
                eco_points_awarded INTEGER NOT NULL DEFAULT 0,
                image_md5 TEXT NOT NULL,
                image_dhash TEXT NOT NULL,
                image_path TEXT,
                status TEXT NOT NULL DEFAULT 'detected',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS decompositions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_id INTEGER NOT NULL UNIQUE,
                user_id INTEGER NOT NULL,
                waste_label TEXT NOT NULL,
                location_id TEXT NOT NULL,
                location_name TEXT NOT NULL,
                location_type TEXT NOT NULL,
                distance_km REAL,
                user_lat REAL,
                user_lng REAL,
                proof_md5 TEXT NOT NULL,
                proof_dhash TEXT NOT NULL,
                proof_path TEXT,
                score INTEGER NOT NULL,
                letter_grade TEXT NOT NULL,
                gpa_value REAL NOT NULL,
                grade_points_awarded INTEGER NOT NULL,
                breakdown_json TEXT NOT NULL,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (scan_id) REFERENCES waste_scans(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )

        # Seed demo account if missing
        demo = conn.execute(
            "SELECT id FROM users WHERE email = ?", ("demo@ecosmart.in",)
        ).fetchone()
        if not demo:
            pw_hash = bcrypt.hashpw(b"EcoSmart@2026", bcrypt.gensalt()).decode("utf-8")
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO users (
                    full_name, username, email, password_hash, city,
                    eco_points, total_grade_points, eco_gpa, current_grade, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Aarav Sharma",
                    "demo_eco",
                    "demo@ecosmart.in",
                    pw_hash,
                    "New Delhi",
                    20,
                    90,
                    9.5,
                    "A+",
                    now,
                ),
            )
            demo_id = cur.lastrowid

            # Seed 2 sample completed scans + decompositions for demo experience
            s1 = conn.execute(
                """
                INSERT INTO waste_scans (
                    user_id, primary_label, confidence, swm_stream, eco_points_awarded,
                    image_md5, image_dhash, image_path, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    demo_id,
                    "plastic",
                    96.4,
                    "Dry Recyclable Waste (Blue Bin)",
                    10,
                    "seed_scan_md5_1",
                    "0f0f0f0f0f0f0f0f",
                    None,
                    "decomposed",
                    now,
                ),
            ).lastrowid

            conn.execute(
                """
                INSERT INTO decompositions (
                    scan_id, user_id, waste_label, location_id, location_name,
                    location_type, distance_km, user_lat, user_lng,
                    proof_md5, proof_dhash, proof_path,
                    score, letter_grade, gpa_value, grade_points_awarded,
                    breakdown_json, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    s1,
                    demo_id,
                    "plastic",
                    "del-mrf-1",
                    "NDMC Dry Waste MRF & Recycling Hub, Connaught Place",
                    "MRF / Dry Recyclable Hub",
                    1.4,
                    28.6139,
                    77.2090,
                    "seed_proof_md5_1",
                    "f0f0f0f0f0f0f0f0",
                    None,
                    94,
                    "A+",
                    10.0,
                    50,
                    json.dumps(
                        {
                            "base_disposal": 40,
                            "unique_proof": 20,
                            "photo_clarity": 14,
                            "location_checkin": 10,
                            "stream_alignment": 10,
                        }
                    ),
                    "Rinsed bottle and dropped at Blue Bin MRF.",
                    now,
                ),
            )

            s2 = conn.execute(
                """
                INSERT INTO waste_scans (
                    user_id, primary_label, confidence, swm_stream, eco_points_awarded,
                    image_md5, image_dhash, image_path, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    demo_id,
                    "cardboard",
                    93.8,
                    "Dry Recyclable Waste (Blue Bin)",
                    10,
                    "seed_scan_md5_2",
                    "1122334455667788",
                    None,
                    "decomposed",
                    now,
                ),
            ).lastrowid

            conn.execute(
                """
                INSERT INTO decompositions (
                    scan_id, user_id, waste_label, location_id, location_name,
                    location_type, distance_km, user_lat, user_lng,
                    proof_md5, proof_dhash, proof_path,
                    score, letter_grade, gpa_value, grade_points_awarded,
                    breakdown_json, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    s2,
                    demo_id,
                    "cardboard",
                    "del-comp-1",
                    "South Delhi Eco Compost & Recovery Center, Okhla",
                    "Composting & Decomposition Center",
                    2.1,
                    28.6139,
                    77.2090,
                    "seed_proof_md5_2",
                    "8877665544332211",
                    None,
                    86,
                    "A",
                    9.0,
                    40,
                    json.dumps(
                        {
                            "base_disposal": 40,
                            "unique_proof": 20,
                            "photo_clarity": 11,
                            "location_checkin": 10,
                            "stream_alignment": 5,
                        }
                    ),
                    "Flattened cartons submitted at Okhla facility.",
                    now,
                ),
            )


def get_user_by_identifier(identifier: str):
    clean = identifier.strip().lower()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE lower(email) = ? OR lower(username) = ?",
            (clean, clean),
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_user(
    full_name: str, username: str, email: str, password_hash: str, city: str = "New Delhi"
) -> dict:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO users (full_name, username, email, password_hash, city, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (full_name.strip(), username.strip().lower(), email.strip().lower(), password_hash, city.strip() or "New Delhi", now),
        )
        user_id = cur.lastrowid
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row)


def create_scan(
    user_id: int,
    primary_label: str,
    confidence: float,
    swm_stream: str,
    eco_points_awarded: int,
    image_md5: str,
    image_dhash: str,
    image_path: str | None = None,
) -> dict:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO waste_scans (
                user_id, primary_label, confidence, swm_stream, eco_points_awarded,
                image_md5, image_dhash, image_path, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'detected', ?)
            """,
            (
                user_id,
                primary_label,
                confidence,
                swm_stream,
                eco_points_awarded,
                image_md5,
                image_dhash,
                image_path,
                now,
            ),
        )
        scan_id = cur.lastrowid
        conn.execute(
            "UPDATE users SET eco_points = eco_points + ? WHERE id = ?",
            (eco_points_awarded, user_id),
        )
        row = conn.execute("SELECT * FROM waste_scans WHERE id = ?", (scan_id,)).fetchone()
        return dict(row)


def get_scan_for_user(scan_id: int, user_id: int):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM waste_scans WHERE id = ? AND user_id = ?",
            (scan_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def record_decomposition(
    scan_id: int,
    user_id: int,
    waste_label: str,
    location_id: str,
    location_name: str,
    location_type: str,
    distance_km: float | None,
    user_lat: float | None,
    user_lng: float | None,
    proof_md5: str,
    proof_dhash: str,
    proof_path: str | None,
    score: int,
    letter_grade: str,
    gpa_value: float,
    grade_points_awarded: int,
    breakdown: dict,
    notes: str = "",
) -> dict:
    now = utc_now_iso()
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM decompositions WHERE scan_id = ?", (scan_id,)
        ).fetchone()
        if existing:
            raise ValueError("This waste scan already has a verified decomposition submission.")

        cur = conn.execute(
            """
            INSERT INTO decompositions (
                scan_id, user_id, waste_label, location_id, location_name, location_type,
                distance_km, user_lat, user_lng, proof_md5, proof_dhash, proof_path,
                score, letter_grade, gpa_value, grade_points_awarded,
                breakdown_json, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scan_id,
                user_id,
                waste_label,
                location_id,
                location_name,
                location_type,
                distance_km,
                user_lat,
                user_lng,
                proof_md5,
                proof_dhash,
                proof_path,
                score,
                letter_grade,
                gpa_value,
                grade_points_awarded,
                json.dumps(breakdown),
                notes,
                now,
            ),
        )
        decomp_id = cur.lastrowid

        conn.execute(
            "UPDATE waste_scans SET status = 'decomposed' WHERE id = ?",
            (scan_id,),
        )

        # Recalculate cumulative grade points & Eco GPA
        agg = conn.execute(
            """
            SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(grade_points_awarded), 0) AS total_gp,
                   COALESCE(AVG(gpa_value), 0.0) AS avg_gpa
            FROM decompositions
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        cnt = int(agg["cnt"])
        total_gp = int(agg["total_gp"])
        avg_gpa = round(float(agg["avg_gpa"]), 2)
        current_grade = grade_from_gpa(avg_gpa, cnt)

        conn.execute(
            """
            UPDATE users
            SET total_grade_points = ?, eco_gpa = ?, current_grade = ?
            WHERE id = ?
            """,
            (total_gp, avg_gpa, current_grade, user_id),
        )

        row = conn.execute("SELECT * FROM decompositions WHERE id = ?", (decomp_id,)).fetchone()
        return dict(row)


def get_user_dashboard(user_id: int) -> dict:
    with get_conn() as conn:
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user_row:
            return {}
        user = dict(user_row)
        user.pop("password_hash", None)

        scans = [
            dict(r)
            for r in conn.execute(
                """
                SELECT s.*,
                       d.id AS decomposition_id,
                       d.location_name,
                       d.location_type,
                       d.distance_km,
                       d.score AS decomp_score,
                       d.letter_grade,
                       d.gpa_value,
                       d.grade_points_awarded,
                       d.proof_path,
                       d.created_at AS decomposed_at
                FROM waste_scans s
                LEFT JOIN decompositions d ON d.scan_id = s.id
                WHERE s.user_id = ?
                ORDER BY s.id DESC
                LIMIT 30
                """,
                (user_id,),
            ).fetchall()
        ]

        total_scans = conn.execute(
            "SELECT COUNT(*) AS c FROM waste_scans WHERE user_id = ?", (user_id,)
        ).fetchone()["c"]
        recyclable_scans = conn.execute(
            "SELECT COUNT(*) AS c FROM waste_scans WHERE user_id = ? AND primary_label != 'trash'",
            (user_id,),
        ).fetchone()["c"]
        decomp_count = conn.execute(
            "SELECT COUNT(*) AS c FROM decompositions WHERE user_id = ?", (user_id,)
        ).fetchone()["c"]

        leaderboard = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, full_name, username, city, eco_points,
                       total_grade_points, eco_gpa, current_grade
                FROM users
                ORDER BY total_grade_points DESC, eco_gpa DESC, eco_points DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        user["rank"] = rank_from_points(user["total_grade_points"], user["eco_points"])
        return {
            "user": user,
            "stats": {
                "total_scans": total_scans,
                "recyclable_scans": recyclable_scans,
                "recyclable_share": round((recyclable_scans / total_scans) * 100) if total_scans else 0,
                "decompositions_verified": decomp_count,
                "pending_decompositions": max(0, total_scans - decomp_count),
            },
            "scans": scans,
            "leaderboard": leaderboard,
        }
