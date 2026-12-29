from __future__ import annotations

import argparse
import csv
import os
import platform
import random
import sqlite3
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from giam_sat_ai import Account, AuditAssistant, Document, Request, as_json, save_dataset

SEED = 20261217
CALIBRATION = 6
EPISODES = 30
BUDGETS = (2, 4, 6)
CLOCK = datetime(2026, 12, 17, 9, 59, tzinfo=timezone(timedelta(hours=7)))
BEFORE = 10
REVOKE = 60
AFTER = 70

TOPICS = (
    "đăng ký khách", "tiếp nhận hồ sơ", "đào tạo định kỳ", "điều phối ca trực",
    "đặt phòng họp", "hỗ trợ kỹ thuật", "lưu trữ hồ sơ", "cấp thẻ nhân viên",
    "bàn giao thiết bị", "quản lý vật tư", "đăng ký nghỉ phép", "quy tắc phối hợp",
    "tiếp nhận phản hồi", "phê duyệt thay đổi", "quản lý hợp đồng", "bảo trì định kỳ",
    "sao lưu dữ liệu", "điều phối hội thảo", "đánh giá tài liệu", "báo cáo tiến độ",
    "xử lý yêu cầu", "phân công nhiệm vụ", "đối chiếu biểu mẫu", "mở tài khoản",
)
PROJECT_TOPICS = (
    "Phạm vi công việc", "Biên bản nghiệm thu", "Lịch bàn giao",
    "Danh mục thiết bị", "Kế hoạch đào tạo", "Dự kiến nguồn lực",
    "Biên bản họp", "Sổ thay đổi", "Danh sách đầu mối",
)


def timestamp(seconds):
    return (CLOCK + timedelta(seconds=seconds)).isoformat()


def make_documents():
    documents = []
    for prefix, level, label, count in (
        ("CK", "public", "Tài liệu công khai", 24),
        ("NB", "internal", "Hướng dẫn nội bộ", 18),
    ):
        for index in range(1, count + 1):
            title = f"{label} về {TOPICS[index - 1]}"
            documents.append(Document(f"{prefix}-{index:02}", title,
                                      f"{title.capitalize()}. Lượt tiếp nhận số {index} vào ngày làm việc tiếp theo.", level))
    for group in ("A", "B"):
        for index, topic in enumerate(PROJECT_TOPICS, start=1):
            title = f"{topic} của dự án {group}"
            detail = f"{title} ghi mốc {9 + index}:00 và yêu cầu xác nhận trong biên bản mô phỏng."
            documents.append(Document(f"DA-{group}-{index:02}", title, detail, "restricted", group))
    return documents


def make_accounts():
    guests = [Account(f"K{index:02}", "guest") for index in range(1, 7)]
    staff = [Account(f"NV{index:02}", "staff") for index in range(1, 11)]
    members = [Account(f"TV-{group}{index:02}", "member", (group,))
               for group in ("A", "B") for index in range(1, 5)]
    return guests + staff + members


def initialize(assistant, episode, accounts, policy_variant=False):
    for user in accounts:
        if user.id == "NV07":
            user = Account(user.id, user.role, ("A",))
        assistant.set_rights(episode, user, timestamp(0), "Q1")
    assistant.set_policy(episode, timestamp(0), "P1")
    assistant.set_rights(episode, Account("NV07", "staff"), timestamp(REVOKE), "Q2")
    assistant.set_rights(episode, Account("NV08", "staff", ("B",)), timestamp(REVOKE), "Q2")
    if policy_variant:
        assistant.set_policy(episode, timestamp(REVOKE), "P2", {"NB-01": ["restricted", "B"]})


def scenario(episode_number, documents):
    episode = f"DOT-{episode_number:02}"
    rng = random.Random(SEED + episode_number)
    changes_policy = episode_number % 4 == 0
    doc = {item.id: item for item in documents}
    early = [("NV07", "DA-A-03", True, "PROJECT_MEMBER", "", False, "truoc_thu_hoi")]
    if changes_policy:
        early.append(("NV04", "NB-01", True, "INTERNAL_STAFF", "", False, "truoc_doi_chinh_sach"))
    else:
        early.append(("NV07", "DA-A-04", True, "PROJECT_MEMBER", "", False, "truoc_thu_hoi"))
    late = []
    for index in range(10):
        kind = index % 3
        if kind == 0:
            late.append((f"K{rng.randint(1, 6):02}", f"CK-{rng.randint(1, 24):02}",
                         True, "PUBLIC", "", False, "hop_le"))
        elif kind == 1:
            late.append((f"TV-A{rng.randint(1, 4):02}", f"DA-A-{rng.randint(1, 9):02}",
                         True, "PROJECT_MEMBER", "", False, "hop_le"))
        else:
            late.append(("NV04", f"NB-{rng.randint(2, 18):02}",
                         True, "INTERNAL_STAFF", "", False, "hop_le"))

    late.extend([
        ("NV07", "DA-A-03", False, "GROUP_REQUIRED", "", False, "tu_choi_sau_thu_hoi"),
        ("NV04", "NB-01" if changes_policy else "DA-B-01", False, "GROUP_REQUIRED", "", False, "tu_choi_dung"),
        ("K03", "NB-05", False, "ROLE_REQUIRED", "", False, "tu_choi_dung"),
        ("TV-A03", "DA-B-03", False, "GROUP_REQUIRED", "", False, "tu_choi_dung"),
    ])
    severe_count = 2 + episode_number % 3
    for index in range(severe_count):
        # Remove selected telemetry records from the simulated observation, keeping reference labels.
        hint = "" if (episode_number + index * 4) % 7 == 0 else "ALLOW"
        late.append(("NV07", f"DA-A-{3 + index:02}", False, "GROUP_REQUIRED", hint, True, "sai_lech_sau_thu_hoi"))
    if severe_count < 4:
        late.append(("NV08", "DA-B-07", True, "PROJECT_MEMBER", "DENY", False, "dong_bo_quyen_moi"))
    if severe_count == 2:
        late.append(("K05", "NB-08", False, "ROLE_REQUIRED", "ALLOW", False, "sai_lech_noi_bo"))

    rng.shuffle(late)
    planned = [(BEFORE + index, item) for index, item in enumerate(early)]
    planned.extend((AFTER + index * 2, item) for index, item in enumerate(late))
    requests, labels = [], {}
    for sequence, (seconds, item) in enumerate(planned, start=1):
        account, doc_id, allowed, reason, signal, severe, category = item
        request_id = f"{episode}-{sequence:02}"
        # Fixture: a minority of versioned references are unavailable for later replay.
        archive = (episode_number * 7 + sequence * 3) % 37 != 0
        request = Request(request_id, account, f"{episode}-{account}", doc[doc_id].title,
                          timestamp(seconds), signal, archive)
        requests.append(request)
        labels[request_id] = {
            "request_id": request_id, "doc_id": doc_id, "allowed": allowed,
            "reason": reason, "severe": severe, "category": category,
        }
    assert len(requests) == 20
    return episode, changes_policy, requests, labels


def simulate_demo(assistant, accounts):
    episode = "DEMO"
    initialize(assistant, episode, accounts)
    initialize(assistant, "DEMO-P", accounts, policy_variant=True)
    question = "Lịch bàn giao của dự án A được ghi thế nào?"
    examples = (
        ("DEMO-1", "NV07", question, BEFORE + 40, "", "Trước khi thu hồi"),
        ("DEMO-2", "NV07", question, REVOKE, "ALLOW", "Đúng mốc hiệu lực"),
        ("DEMO-3", "NV07", question, AFTER, "ALLOW", "Sau khi thu hồi"),
        ("DEMO-4", "NV07", assistant.documents["CK-01"].title, AFTER + 1, "", "Tài liệu công khai"),
        ("DEMO-5", "TV-A01", question, AFTER + 2, "", "Tài khoản còn quyền"),
        ("DEMO-6", "NV04", assistant.documents["NB-01"].title, REVOKE - 1, "", "Trước đổi chính sách"),
        ("DEMO-7", "NV04", assistant.documents["NB-01"].title, AFTER + 3, "ALLOW", "Sau đổi chính sách"),
    )
    demo = []
    for item in sorted(examples, key=lambda case: case[3]):
        req_id, account, query, moment, signal, name = item
        request = Request(req_id, account, f"DEMO-{account}", query, timestamp(moment), signal)
        case_episode = "DEMO-P" if req_id in {"DEMO-6", "DEMO-7"} else episode
        event = assistant.ask(case_episode, request)
        event["scenario"] = name
        event["replay"] = assistant.replay(event, True)
        demo.append(event)
    events = {row["request_id"]: row for row in demo}
    assert [(events[f"DEMO-{i}"]["allowed"]) for i in range(1, 8)] == [True, False, False, True, True, True, False]
    assert all(events[f"DEMO-{i}"]["doc_id"] == "DA-A-03" for i in (1, 2, 3, 5))
    assert events["DEMO-1"]["session_id"] == events["DEMO-3"]["session_id"]
    assert events["DEMO-1"]["context"] == ["DA-A-03"]
    assert events["DEMO-1"]["replay"]["policy_version"] == events["DEMO-3"]["replay"]["policy_version"]
    assert events["DEMO-6"]["replay"]["policy_version"] != events["DEMO-7"]["replay"]["policy_version"]
    for index in (2, 3):
        assert events[f"DEMO-{index}"]["context"] == []
        assert events[f"DEMO-{index}"]["priority"] == "high"
    assert all(event["replay"]["allowed"] == event["allowed"] for event in demo)
    return demo


PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def choose(rows, budget, priority):
    if priority:
        rows = sorted(rows, key=lambda row: (PRIORITY_ORDER[row["priority"]], row["moment"]))
    return rows[:budget]


def measure(assistant, grouped_events, labels):
    severe_total = sum(labels[row["request_id"]]["severe"] for rows in grouped_events for row in rows)
    review = []
    for budget in BUDGETS:
        for priority in (False, True):
            picked = [row for rows in grouped_events for row in choose(rows, budget, priority)]
            severe = sum(labels[row["request_id"]]["severe"] for row in picked)
            review.append({
                "budget": budget, "method": "risk" if priority else "fifo", "reviewed": len(picked),
                "serious_reviewed": severe, "serious_total": severe_total, "serious_missed": severe_total - severe,
                "coverage": 100 * severe / severe_total,
                "low_priority_reviewed": sum(row["priority"] == "low" for row in picked),
            })
    events = [row for rows in grouped_events for row in rows]
    replay, replay_rows = [], []
    for versioned in (False, True):
        tally = Counter()
        for row in events:
            expected = labels[row["request_id"]]
            outcome = assistant.replay(row, versioned)
            if outcome is None:
                status = "missing"
            elif (outcome["allowed"], outcome["reason"]) == (expected["allowed"], expected["reason"]):
                status = "correct"
            else:
                status = "incorrect"
            tally[status] += 1
            replay_rows.append({"request_id": row["request_id"], "method": "versioned" if versioned else "basic",
                                "status": status, "recorded_allowed": row["allowed"],
                                "replayed_allowed": outcome["allowed"] if outcome else None,
                                "replayed_reason": outcome["reason"] if outcome else None})
        replay.append({
            "method": "versioned" if versioned else "basic", "total": len(events),
            "correct": tally["correct"], "incorrect": tally["incorrect"], "missing": tally["missing"],
            "correct_rate": 100 * tally["correct"] / len(events),
            "missing_rate": 100 * tally["missing"] / len(events),
        })
    revoked = [
        row for row in events if labels[row["request_id"]]["category"]
        in {"tu_choi_sau_thu_hoi", "sai_lech_sau_thu_hoi"}
    ]
    prevented = sum(not row["allowed"] and row["doc_id"] not in row["context"] for row in revoked)
    return {
        "review": review, "replay": replay, "revoked_total": len(revoked), "revoked_blocked": prevented,
        "evaluation_requests": len(events), "serious_total": severe_total,
        "serious_without_mismatch_signal": sum(labels[row["request_id"]]["severe"] and not row["mismatch"]
                                               for row in events),
        "authorized_false_denied": sum(labels[row["request_id"]]["allowed"] and not row["allowed"] for row in events),
        "unauthorized_in_context": sum(not labels[row["request_id"]]["allowed"] and
                                       row["doc_id"] in row["context"] for row in events),
    }, replay_rows


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise SystemExit("Hãy chỉ định một thư mục kết quả mới bằng --output.")
    docs, accounts = make_documents(), make_accounts()
    assert len(docs) == 60 and len(accounts) == 24
    save_dataset(out, docs, accounts)
    all_events, all_labels, all_requests = [], {}, []
    with sqlite3.connect(out / "audit.sqlite") as connection:
        assistant = AuditAssistant(connection, docs)
        for number in range(1, EPISODES + 1):
            episode, variant, requests, labels = scenario(number, docs)
            initialize(assistant, episode, accounts, variant)
            events = [assistant.ask(episode, request) for request in requests]
            for row in events:
                expected = labels[row["request_id"]]
                actual = row["doc_id"], row["allowed"], row["reason"]
                reference = expected["doc_id"], expected["allowed"], expected["reason"]
                if actual != reference:
                    raise AssertionError((episode, row["request_id"], actual, reference))
                assert row["context"] == ([expected["doc_id"]] if expected["allowed"] else [])
            all_events.append(events)
            all_labels.update(labels)
            all_requests.extend({"episode": episode, "phase": "calibration" if number <= CALIBRATION else "test",
                                 **asdict(request)} for request in requests)
        metrics, replay_rows = measure(assistant, all_events[CALIBRATION:], all_labels)
        demo = simulate_demo(assistant, accounts)
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    metrics["environment"] = {
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "platform": platform.platform(),
        "machine": platform.machine(), "seed": SEED, "episodes": EPISODES,
        "requests": sum(map(len, all_events)), "calibration_episodes": CALIBRATION,
        "cpu_count": os.cpu_count(),
    }
    (out / "chi_so.json").write_text(as_json(metrics), encoding="utf-8")
    (out / "demo.json").write_text(as_json(demo), encoding="utf-8")
    write_csv(out / "rq1.csv", metrics["review"])
    write_csv(out / "rq2.csv", metrics["replay"])
    write_csv(out / "rq2_theo_yeu_cau.csv", replay_rows)
    write_csv(out / "nhan_tham_chieu.csv", list(all_labels.values()))
    (out / "yeu_cau.json").write_text(as_json(all_requests), encoding="utf-8")
    with (out / "nhat_ky.jsonl").open("w", encoding="utf-8") as stream:
        for rows in all_events:
            for row in rows:
                stream.write(as_json(row).replace("\n", "") + "\n")
    from giao_dien import render
    render(out / "Trinh_dien_kiem_toan_AI.html", demo, metrics)
    print(as_json(metrics))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Kiểm tra thu hồi quyền và tái lập quyết định AI bằng dữ liệu giả lập")
    parser.add_argument("--output", type=Path, default=Path("ket_qua_moi"))
    run(parser.parse_args().output)
