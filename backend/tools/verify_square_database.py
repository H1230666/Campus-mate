"""广场持久化验收：独立进程连接同一数据库，且仅清理本次标记的数据。

默认使用独立SQLite文件；传 --mysql 时从DATABASE_URL读取测试库连接，绝不输出口令。
从backend目录运行：python tools/verify_square_database.py [--mysql]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def worker(mode: str) -> None:
    from datetime import UTC, datetime, timedelta

    from fastapi.testclient import TestClient
    from sqlalchemy import delete, text

    from app.db.session import SessionLocal, engine
    from app.main import app
    from app.models.invitation import Invitation

    marker = os.environ["SQUARE_VERIFICATION_MARKER"]
    client = TestClient(app)
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    if mode in {"seed", "insert"}:
        count = 12 if mode == "seed" else 1
        with SessionLocal() as db:
            rows = []
            for i in range(count):
                row = Invitation(
                    title=f"广场验收邀约{i + 1:02d}",
                    type="study",
                    location="测试图书馆",
                    start_time=now + timedelta(days=2),
                    current_count=1,
                    max_count=4,
                    status="recruiting",
                    publisher_id=1900000000,
                    description=marker,
                    created_at=now + timedelta(hours=1)
                    if mode == "insert"
                    else now - timedelta(hours=2),
                    updated_at=now,
                )
                db.add(row)
                db.flush()
                rows.append(row.id)
            db.commit()
            print(json.dumps({"ids": rows}))
    elif mode == "first":
        ids = json.loads(os.environ["SQUARE_VERIFICATION_IDS"])
        data = client.get("/api/invitations", params={"type": "study", "page_size": 2}).json()
        assert data["has_more"] and data["next_cursor"], data
        assert ids[0] in [
            x["id"]
            for x in client.get("/api/invitations", params={"page_size": 10000}).json()["list"]
        ]
        assert client.get(f"/api/invitations/{ids[0]}").json()["title"] == "广场验收邀约01"
        with SessionLocal() as db:
            version = (
                db.scalar(text("SELECT VERSION()"))
                if engine.dialect.name == "mysql"
                else db.scalar(text("SELECT sqlite_version()"))
            )
        print(json.dumps({"first": data, "dialect": engine.dialect.name, "version": version}))
    elif mode == "read":
        ids = set(json.loads(os.environ["SQUARE_VERIFICATION_IDS"]))
        initial = json.loads(os.environ["SQUARE_VERIFICATION_FIRST"])
        cursor = initial["next_cursor"]
        seen = [x["id"] for x in initial["list"]]
        count = 0
        while cursor:
            response = client.get(
                "/api/invitations", params={"type": "study", "page_size": 2, "cursor": cursor}
            )
            assert response.status_code == 200, response.text
            data = response.json()
            seen.extend(x["id"] for x in data["list"])
            cursor = data["next_cursor"]
            count += 1
            assert count < 1000, "cursor loop"
        assert ids <= set(seen), "original rows missing after restart/pagination"
        assert len(seen) == len(set(seen)), "duplicate records while paginating"
        inserted_id = int(os.environ["SQUARE_VERIFICATION_INSERTED"])
        assert inserted_id not in seen, "new insert leaked into previous page snapshot"
        refreshed = client.get("/api/invitations", params={"type": "study", "page_size": 50}).json()
        assert inserted_id in [x["id"] for x in refreshed["list"]]
        limit = client.get("/api/invitations", params={"pageSize": 10000}).json()
        assert limit["page_size"] == 50 and len(limit["list"]) <= 50
        params = {
            "type": "study",
            "status": "recruiting",
            "page_size": 50,
            "start_from": (now + timedelta(days=1)).replace(tzinfo=UTC).isoformat(),
            "start_to": (now + timedelta(days=3)).replace(tzinfo=UTC).isoformat(),
        }
        combined = client.get("/api/invitations", params=params)
        assert combined.status_code == 200, combined.text
        assert ids <= {x["id"] for x in combined.json()["list"]}
        print(
            json.dumps(
                {
                    "restart_read": "PASS",
                    "cursor_pagination": "PASS",
                    "insert_isolation": "PASS",
                    "combined_filters": "PASS",
                    "page_size_cap": "PASS",
                    "verified_original_rows": len(ids),
                }
            )
        )
    elif mode == "cleanup":
        with SessionLocal() as db:
            result = db.execute(delete(Invitation).where(Invitation.description == marker))
            db.commit()
            print(json.dumps({"cleanup_rows": result.rowcount}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql", action="store_true", help="使用DATABASE_URL指定的MySQL测试库")
    parser.add_argument("--output", type=Path, help="验收JSON输出路径")
    parser.add_argument(
        "--worker", choices=["seed", "insert", "first", "read", "cleanup"], help=argparse.SUPPRESS
    )
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
        return
    env = os.environ.copy()
    marker = "square-verify-" + uuid4().hex
    env.update(
        APP_ENV="test",
        AUTH_SECRET="square-verification-secret-0123456789abcdef",
        PYTHONIOENCODING="utf-8",
        SQUARE_VERIFICATION_MARKER=marker,
    )
    database = None
    if args.mysql:
        url = env.get("DATABASE_URL", "")
        if not url.startswith(("mysql://", "mysql+pymysql://")):
            parser.error("--mysql 需要通过DATABASE_URL设置独立MySQL测试库")
    else:
        directory = BACKEND / ".verification"
        directory.mkdir(exist_ok=True)
        database = directory / (marker + ".db")
        env["DATABASE_URL"] = "sqlite:///" + database.as_posix()

    def run(mode: str) -> dict:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", mode],
            cwd=BACKEND,
            env=env,
            text=True,
            encoding="utf-8",
            capture_output=True,
        )
        if result.returncode:
            # 避免连接失败时日志意外包含连接口令。
            raise RuntimeError(f"验收子进程 {mode} 失败；请检查数据库连接/表结构并单独运行排查。")
        return json.loads(result.stdout.strip().splitlines()[-1])

    cleanup = None
    try:
        seeded = run("seed")
        env["SQUARE_VERIFICATION_IDS"] = json.dumps(seeded["ids"])
        first = run("first")
        env["SQUARE_VERIFICATION_FIRST"] = json.dumps(first["first"])
        inserted = run("insert")
        env["SQUARE_VERIFICATION_INSERTED"] = str(inserted["ids"][0])
        result = run("read")
        result.update(
            dialect=first["dialect"], server_version=first["version"], separate_processes=4
        )
    finally:
        cleanup = run("cleanup")
        if database and database.exists():
            database.unlink()
    result.update(cleanup)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
