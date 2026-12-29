# Nguyên mẫu quản trị, giám sát và kiểm toán AI

Nguyên mẫu kiểm tra quyền dùng tài liệu trước khi chuẩn bị ngữ cảnh cho trợ lý tra cứu. Kịch bản chính dùng tài khoản NV07, cùng phiên và cùng câu hỏi về tài liệu DA-A-03 trước và sau mốc thu hồi quyền.

## Mở bản trình diễn

Giải nén gói ZIP và mở `ket_qua/Trinh_dien_kiem_toan_AI.html` bằng trình duyệt. Mở các dòng 09:59:50, 10:00:00 và 10:00:10 để xem quyết định, tài liệu vào ngữ cảnh, quyền và chính sách được áp dụng. Cột kiểm toán hiển thị kết quả tính lại từ lịch sử đã lưu. Giao diện đọc bản kết quả chạy kèm và hoạt động offline.

## Chạy lại

Dùng Python 3.10 trở lên. Mã nguồn sử dụng thư viện chuẩn Python và SQLite tích hợp.

```bash
python chay_thuc_nghiem.py --output ket_qua_moi
```

Mỗi lượt chạy ghi vào một thư mục kết quả mới hoặc còn trống. Trên Windows có thể dùng `py chay_thuc_nghiem.py --output ket_qua_moi`. Hạt giống của bộ sinh kịch bản là 20261217. Chương trình chạy 6 đợt kiểm tra cấu hình, 24 đợt kiểm thử và 7 lượt trình diễn độc lập với bộ số liệu đối chứng.

## Mã nguồn và bằng chứng

| Tệp | Nội dung |
|---|---|
| `giam_sat_ai.py` | Truy xuất TF–IDF, quyết định theo quyền hiệu lực, nhật ký SQLite và tái lập |
| `chay_thuc_nghiem.py` | Sinh kho tài liệu, tài khoản, kịch bản, nhãn và chạy đối chứng |
| `giao_dien.py` | Tạo bản HTML xem kết quả và dòng thời gian |
| `ket_qua/chi_so.json`, `rq1.csv`, `rq2.csv` | Số liệu tổng hợp dùng trong báo cáo |
| `ket_qua/rq2_theo_yeu_cau.csv`, `nhan_tham_chieu.csv` | Kết quả tái lập từng yêu cầu và nhãn chấm độc lập |
| `ket_qua/audit.sqlite`, `demo.json`, `nhat_ky.jsonl` | Lịch sử quyền và chính sách, quyết định, ngữ cảnh và tham chiếu kiểm toán |
| `ket_qua/documents.json`, `accounts.json`, `yeu_cau.json` | Tài liệu, tài khoản và yêu cầu giả lập |

Bản chạy sinh câu trả lời bằng cách trích tài liệu được phép. Các tỷ lệ thu được đánh giá kiểm soát truy cập, giám sát và kiểm toán trên kịch bản giả lập. Tài khoản và phiên do bộ mô phỏng cấp. Việc đánh giá mô hình ngôn ngữ, tải đồng thời và xác thực thật nằm ngoài phạm vi của nguyên mẫu.
