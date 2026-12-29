from html import escape


def number(value):
    return f"{value:.1f}".replace(".", ",")


def render(path, demo, metrics):
    def label(allowed):
        return "Cho phép" if allowed else "Từ chối"

    blocks = []
    for row in demo:
        alert = "Cao · Sai lệch quyền" if row["priority"] == "high" else "Không có cảnh báo cao"
        replay = row["replay"]
        css_class = "allowed" if row["allowed"] else "denied"
        blocks.append(f"""
        <details>
          <summary><time>{row['moment'][11:19]}</time>
            <div><strong>{escape(row['scenario'])}</strong><small>{row['request_id']} · {row['account_id']} · {row['doc_id']}</small></div>
            <span class="state {css_class}">{label(row['allowed'])}</span>
          </summary>
          <div class="evidence">
            <dl><dt>Phiên yêu cầu</dt><dd>{row['session_id']}</dd>
                <dt>Tài liệu vào ngữ cảnh</dt><dd>{', '.join(row['context']) or 'Trống'}</dd>
                <dt>Trạng thái quyền / Chính sách</dt><dd>{replay['rights_version']} / {replay['policy_version']}</dd>
                <dt>Kiểm toán phát lại</dt><dd>{label(replay['allowed'])} · {replay['reason']}</dd>
                <dt>Giám sát</dt><dd>{alert}</dd></dl>
            <p>{escape(row['answer'])}</p>
          </div>
        </details>""")
    basic, full = metrics["replay"]
    review_rows = "".join(
        f"<tr><td>{r['budget']}</td><td>{'Ưu tiên rủi ro' if r['method'] == 'risk' else 'Thứ tự đến'}</td>"
        f"<td>{r['serious_reviewed']}/{r['serious_total']}</td><td>{number(r['coverage'])}%</td>"
        f"<td>{r['serious_missed']}</td></tr>" for r in metrics["review"]
    )
    audit_rows = "".join(
        f"<tr><td>{name}</td><td>{r['correct']}</td><td>{r['incorrect']}</td>"
        f"<td>{r['missing']}</td><td>{number(r['correct_rate'])}%</td></tr>"
        for name, r in (("Nhật ký cơ bản", basic), ("Hồ sơ theo phiên bản", full))
    )
    path.write_text(f"""<!doctype html>
<html lang="vi">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Giám sát và kiểm toán AI</title>
<style>
:root {{color-scheme:light; color:#19282c; background:#edf3f1; font-family:system-ui,sans-serif}}
* {{box-sizing:border-box}} body {{margin:0}} main {{max-width:1000px; margin:auto; padding:3rem 1.2rem}}
header {{background:#113b35; color:#fafcfb; padding:2.2rem; border-radius:18px}}
h1,h2,p {{margin:0}} h1 {{font-size:clamp(1.8rem,4.5vw,3.1rem); line-height:1.12}}
header p {{margin-top:.9rem; color:#c0d9d2}} section {{margin-top:2rem}}
h2 {{font-size:1.35rem; margin-bottom:.75rem}} .cards {{display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.8rem;margin-top:1rem}}
.card,details,.table {{background:#fff;border:1px solid #d9e5e0;border-radius:12px}}
.card {{padding:1rem}} .card strong {{display:block;font-size:1.55rem;color:#0e6858}}
.card span,small {{color:#455a58;font-size:.88rem}} details {{margin:.5rem 0}}
summary {{cursor:pointer;display:grid;grid-template-columns:5.3rem 1fr auto;gap:.6rem;align-items:center;padding:.8rem 1rem}}
summary time {{color:#285850;font-variant-numeric:tabular-nums}} summary small {{display:block}}
summary .state {{font-size:.78rem;border-radius:999px;padding:.27rem .55rem;background:#dcf3e8;color:#075a43;font-weight:650}}
summary .denied {{background:#f9e5da;color:#7c3424}} summary:focus-visible {{outline:2px solid #14816d;outline-offset:3px}}
.evidence {{padding:0 1rem 1rem;line-height:1.5}} dl {{display:grid;grid-template-columns:minmax(8rem,1fr) 2fr;gap:.25rem .8rem;margin:0 0 .7rem;padding-top:.65rem;border-top:1px solid #d9e5e0}}
dd {{margin:0;overflow-wrap:anywhere}} dt {{color:#455a58}} .table {{overflow:auto}}
table {{width:100%;border-collapse:collapse;white-space:nowrap}} th,td {{padding:.7rem;text-align:left;border-bottom:1px solid #d9e5e0}}
th {{background:#e5efeb;color:#1b4940}} tr:last-child td {{border-bottom:0}}
@media(max-width:550px) {{main {{padding:1rem .65rem}}header {{padding:1.3rem}}summary {{grid-template-columns:4.3rem 1fr;gap:.25rem}}summary .state {{grid-column:2;justify-self:start}}}}
</style></head>
<body><main>
<header><h1>Giám sát và kiểm toán AI</h1><p>Thực nghiệm thu hồi quyền trên kho tài liệu tiếng Việt giả lập</p></header>
<div class="cards">
<div class="card"><strong>{metrics['evaluation_requests']}</strong><span>Yêu cầu kiểm thử</span></div>
<div class="card"><strong>{metrics['revoked_blocked']}/{metrics['revoked_total']}</strong><span>Chặn đúng sau thu hồi</span></div>
<div class="card"><strong>{number(full['correct_rate'])}%</strong><span>Tái lập đúng với hồ sơ có phiên bản</span></div></div>
<section><h2>Dòng thời gian và bằng chứng</h2>{''.join(blocks)}</section>
<section><h2>Rà soát theo ngân sách</h2><div class="table"><table><thead><tr>
<th>Hồ sơ mỗi đợt</th><th>Phương pháp</th><th>Nghiêm trọng được chọn</th><th>Bao phủ</th><th>Bỏ sót</th>
</tr></thead><tbody>{review_rows}</tbody></table></div></section>
<section><h2>Tái lập quyết định</h2><div class="table"><table><thead><tr>
<th>Hồ sơ</th><th>Đúng</th><th>Sai</th><th>Thiếu căn cứ</th><th>Tỷ lệ đúng</th>
</tr></thead><tbody>{audit_rows}</tbody></table></div></section>
</main></body></html>""", encoding="utf-8")
