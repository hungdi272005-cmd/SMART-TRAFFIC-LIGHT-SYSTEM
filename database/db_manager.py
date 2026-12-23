"""Tầng dữ liệu: lưu và đọc lịch sử giao thông trong SQLite."""

import os
import sqlite3
from contextlib import closing
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "traffic_history.db")
RECORD_KEYS = ("id", "full_time", "n1", "n2", "green1", "green2", "mode")
EMPTY_SUMMARY = {"total_records": 0, "avg_n1": 0, "avg_n2": 0, "max_n1": 0, "max_n2": 0}


def _run(sql, params=(), commit=False):
    """Mở kết nối, chạy một câu lệnh rồi luôn đóng kết nối (kể cả khi lỗi)."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute(sql, params).fetchall()
        if commit:
            conn.commit()
        return rows


def create_schema():
    _run("""
        CREATE TABLE IF NOT EXISTS traffic_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            n1 INTEGER,
            n2 INTEGER,
            green1 INTEGER,
            green2 INTEGER,
            yellow INTEGER,
            mode TEXT
        )
    """, commit=True)


def save_record(n1, n2, green1, green2, yellow=3, mode="AUTO"):
    """Ghi một bản ghi mật độ xe và thời gian đèn."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        _run("INSERT INTO traffic_logs (timestamp, n1, n2, green1, green2, yellow, mode) "
             "VALUES (?, ?, ?, ?, ?, ?, ?)",
             (now, n1, n2, green1, green2, yellow, mode), commit=True)
    except sqlite3.Error as exc:
        print(f"[DB ERROR] Không thể lưu log: {exc}")


def fetch_latest(limit=20):
    """N bản ghi gần nhất, sắp từ cũ đến mới để vẽ biểu đồ."""
    try:
        rows = _run("SELECT id, timestamp, n1, n2, green1, green2, mode "
                    "FROM traffic_logs ORDER BY id DESC LIMIT ?", (limit,))
    except sqlite3.Error as exc:
        print(f"[DB ERROR] Lỗi truy vấn: {exc}")
        return []

    records = []
    for row in reversed(rows):
        record = dict(zip(RECORD_KEYS, row))
        record["time"] = record["full_time"].split(" ")[-1]   # Chỉ lấy HH:MM:SS
        records.append(record)
    return records


def summary():
    """Tổng số bản ghi, trung bình và đỉnh số xe của hai trục."""
    try:
        total, avg1, avg2, peak1, peak2 = _run(
            "SELECT COUNT(*), AVG(n1), AVG(n2), MAX(n1), MAX(n2) FROM traffic_logs")[0]
    except sqlite3.Error:
        return dict(EMPTY_SUMMARY)
    return {"total_records": total or 0,
            "avg_n1": round(avg1 or 0, 1), "avg_n2": round(avg2 or 0, 1),
            "max_n1": peak1 or 0, "max_n2": peak2 or 0}


create_schema()
