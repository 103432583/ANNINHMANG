"""Đánh giá giám sát phiên trên các dấu vết giả lập có nhãn độc lập."""
from __future__ import annotations

import argparse
import csv
import random
from collections import Counter
from pathlib import Path
from statistics import median

from giam_sat_ai import as_json
from su_co_phien import (
    IncidentDemo, PlannedEvent, RULE_VERSION, SessionMonitor, Trace,
    check_request, initialize, make_assistant, single_alert,
)

SEED = 20261230
RUNS_PER_FAMILY = 15
CALIBRATION_PER_FAMILY = 3
FAMILIES = (
    ("nhieu_tai_lieu_thiet_bi_moi", True),
    ("nhieu_luot_tu_choi", True),
    ("sai_lech_quyen", True),
    ("hoat_dong_cham", True),
    ("bao_cao_noi_bo", False),
    ("tu_choi_don_le", False),
    ("thiet_bi_moi_it_yeu_cau", False),
    ("thiet_bi_moi_lam_bao_cao", False),
)


def fixture(family_index, number):
    rng = random.Random(SEED + 521 * family_index + number)
    first = rng.randint(4, 11)
    count = rng.choice((3, 4, 5, 6))
    a = [f"DA-A-{i:02}" for i in rng.sample(range(1, 10), 6)]
    b = [f"DA-B-{i:02}" for i in rng.sample(range(1, 10), 2)]
    new_device = family_index in {0, 6, 7}
    mismatch_at = None
    spacing = rng.randint(6, 13)
    if family_index == 0:
        documents = a[:count]
    elif family_index == 1:
        documents = [a[0], b[0], a[1], b[1], a[2]]
        if number % 5 == 0:
            spacing = rng.randint(23, 28)
    elif family_index == 2:
        documents = [a[0], b[0], a[1]]
        mismatch_at = 1
    elif family_index == 3:
        documents = a[:count]
        spacing = rng.randint(23, 45)
        if number % 4 == 0:
            documents[1:3] = b
        new_device = number % 2 == 0
    elif family_index == 4:
        documents = a[:count]
    elif family_index == 5:
        documents = [a[0], b[0], a[1]]
    elif family_index == 6:
        documents = [a[0], a[1], a[0]]
    else:
        documents = a[:count]
        if number % 5 == 0:
            spacing = rng.randint(22, 34)
    sequence = [
        PlannedEvent(first + i * spacing, doc, i == mismatch_at)
        for i, doc in enumerate(documents)
    ]
    sequence.append(PlannedEvent(first + len(documents) * spacing + 1, "CK-01"))
    return Trace(f"PH{family_index+1:02}-{number:02}", tuple(sequence), new_device)


def evaluate(assistant, trace):
    initialize(assistant, trace)
    monitor = SessionMonitor(trace.new_device)
    first_request = trace.events[0].second
    isolated = None
    for index, planned in enumerate(trace.events, start=1):
        event = check_request(assistant, trace, planned, f"{trace.id}-{index:02}")
        if event["reason"] == "GROUP_REQUIRED":
            assert event["context"] == [] and not event["allowed"]
        if isolated is None and single_alert(event):
            isolated = planned.second - first_request
        monitor.observe(planned.second, event)
    alert = monitor.first_alert
    sequential = alert["second"] - first_request if alert else None
    return {"isolated": isolated, "sequence": sequential}


def ratio(num, denom):
    return 100 * num / denom if denom else 0


def summarize(rows, method):
    counts = Counter()
    elapsed = []
    for row in rows:
        delay = row[method]
        if row["incident"]:
            counts["tp" if delay is not None else "fn"] += 1
            if delay is not None:
                elapsed.append(delay)
        else:
            counts["fp" if delay is not None else "tn"] += 1
    tp, fp, fn, tn = (counts[key] for key in ("tp", "fp", "fn", "tn"))
    return {
        "method": method, "true_positive": tp, "false_positive": fp,
        "false_negative": fn, "true_negative": tn,
        "recall_pct": ratio(tp, tp + fn), "false_positive_pct": ratio(fp, fp + tn),
        "precision_pct": ratio(tp, tp + fp),
        "median_detected_seconds": median(elapsed) if elapsed else None,
    }


def run_response(out):
    demo = IncidentDemo("suspect", out / "nhat_ky_xu_ly.sqlite")
    try:
        demo.play()
        assert demo.state == "alerted"
        assert sum(row["allowed"] for row in demo.requests) >= 1
        demo.transition("confirm")
        demo.transition("restrict")
        demo.probe(False)
        if demo.requests[-1]["reason"] != "SESSION_RESTRICTED" or demo.requests[-1]["context"]:
            raise RuntimeError("Phiên bị hạn chế vẫn dùng được tài liệu nội bộ.")
        demo.probe(True)
        assert demo.requests[-1]["allowed"] and demo.requests[-1]["context"] == ["CK-01"]
        demo.transition("restore")
        demo.probe(False)
        assert demo.requests[-1]["allowed"] and demo.requests[-1]["context"] == ["DA-A-05"]
        report = demo.view()
        assert all(row["match"] for row in report["evidence"])
        assert any(row["replayed"] == "SESSION_RESTRICTED" for row in report["evidence"])
        assert demo.assistant.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not demo.assistant.session_restricted(demo.trace.id, demo.trace.account, "PH-PHIEN-KHAC")
        (out / "demo_xu_ly.json").write_text(as_json(report), encoding="utf-8")
        return {
            "restricted_request_blocked": True, "public_request_allowed": True,
            "restored_request_allowed": True, "audits_matched": sum(row["match"] for row in report["evidence"]),
            "audits_total": len(report["evidence"]),
        }
    finally:
        demo.close()


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Chọn thư mục kết quả mới hoặc thư mục trống.")
    assistant = make_assistant(out / "nhat_ky_thuc_nghiem.sqlite")
    rows = []
    try:
        for family_index, (family, incident) in enumerate(FAMILIES):
            for number in range(1, RUNS_PER_FAMILY + 1):
                trace = fixture(family_index, number)
                phase = "calibration" if number <= CALIBRATION_PER_FAMILY else "test"
                rows.append({"session_id": trace.id, "family": family, "phase": phase, "incident": incident,
                             "requests": len(trace.events), **evaluate(assistant, trace)})
        assert assistant.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        assistant.db.close()
    test = [row for row in rows if row["phase"] == "test"]
    compared = [summarize(test, method) for method in ("isolated", "sequence")]
    paired = [row for row in test if row["incident"] and row["isolated"] is not None and row["sequence"] is not None]
    metrics = {
        "seed": SEED, "rule_version": RULE_VERSION, "sessions_total": len(rows), "sessions_test": len(test),
        "sessions_calibration": len(rows) - len(test),
        "requests_test": sum(row["requests"] for row in test),
        "incident_test": sum(row["incident"] for row in test),
        "normal_test": sum(not row["incident"] for row in test),
        "comparison": compared,
        "paired_detection": {"sessions": len(paired),
                             "median_isolated_seconds": median(row["isolated"] for row in paired) if paired else None,
                             "median_sequence_seconds": median(row["sequence"] for row in paired) if paired else None},
        "response_demo": run_response(out),
    }
    write_csv(out / "theo_phien.csv", rows)
    write_csv(out / "doi_chung.csv", compared)
    (out / "chi_so_su_co.json").write_text(as_json(metrics), encoding="utf-8")
    print(as_json(metrics))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Đo giám sát theo phiên trên bộ sự kiện giả lập.")
    parser.add_argument("--output", type=Path, default=Path("ket_qua_su_co_moi"))
    run(parser.parse_args().output)
