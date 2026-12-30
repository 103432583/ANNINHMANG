# Nguyên mẫu quản trị, giám sát và kiểm toán AI

Nguyên mẫu kiểm tra quyền dùng tài liệu trước khi chuẩn bị ngữ cảnh cho trợ lý tra cứu. Kịch bản chính dùng tài khoản NV07, cùng phiên và cùng câu hỏi về tài liệu DA-A-03 trước và sau mốc thu hồi quyền.

## Mở bản xem kết quả thu hồi quyền đã lưu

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

## Demo tương tác chung

Trong thư mục đã giải nén, chạy:

```bash
python mo_demo_su_co.py
```

Trình duyệt mở địa chỉ cục bộ `http://127.0.0.1:8765`. Trên Windows, dùng `py mo_demo_su_co.py` nếu máy gọi Python qua Windows Launcher. Giữ cửa sổ dòng lệnh trong lúc demo. Nếu cổng đã được dùng, thêm `--port 8766` rồi mở địa chỉ mà chương trình in ra.

Trong cùng trang, bấm **Thu hồi quyền và kiểm toán** hoặc **Xử lý sự cố theo phiên** để đổi luồng demo. Hai bên giữ trạng thái riêng khi chuyển.

### Demo thu hồi quyền

1. Bấm **Hỏi trước khi thu hồi**.
2. Bấm **Thu hồi quyền**. Có thể bấm **Hỏi đúng mốc hiệu lực** để kiểm tra mốc 10:00:00.
3. Bấm **Hỏi lại sau khi thu hồi**. Xem quyết định bị từ chối và ngữ cảnh trống.
4. Mở **Kiểm toán phát lại quyết định thu hồi** để đối chiếu Q1 và Q2. Thử tài liệu công khai và một thành viên còn quyền nếu cần.

### Demo xử lý sự cố theo phiên

1. Chọn **Phiên nghi vấn · thiết bị mới**, bấm **Nạp lại kịch bản** và **Phát tới cảnh báo**.
2. Xem các yêu cầu làm căn cứ trong **Dòng thời gian và bằng chứng**. Cảnh báo dựa trên các sự kiện giả lập và không chứng minh danh tính hay ý đồ của người sử dụng.
3. Bấm **Xác nhận cần xử lý** rồi **Tạm hạn chế phiên**. Bấm **Thử tài liệu nội bộ** và **Thử tài liệu công khai** để xem quyết định và ngữ cảnh.
4. Bấm **Khôi phục phiên** và **Thử tài liệu nội bộ**. Xem **Kiểm toán phát lại** để đối chiếu cả trạng thái trước và sau khôi phục. Bấm **Tải bằng chứng phiên (JSON)** nếu cần giữ hồ sơ của lượt tương tác.
5. Chọn **Phiên làm báo cáo · thiết bị quen thuộc**, bấm **Nạp lại kịch bản** rồi phát để đối chứng. Dấu vết demo ở hai phiên dùng cùng danh sách tài liệu và khác tín hiệu thiết bị.

Chương trình chỉ phục vụ các phiên giả lập trên địa chỉ 127.0.0.1. Lượt tương tác lưu trong bộ nhớ đến khi nạp lại hoặc dừng chương trình. Lượt thực nghiệm đóng gói kèm cơ sở dữ liệu SQLite để xem lại.

### Chạy lại đối chứng theo phiên

```bash
python danh_gia_su_co.py --output ket_qua_su_co_moi
```

Chọn thư mục kết quả mới hoặc trống. Kết quả dùng trong báo cáo nằm ở `ket_qua_su_co`. `doi_chung.csv` tổng hợp số phát hiện đúng, báo động giả, phiên bỏ sót và trung vị độ trễ. `theo_phien.csv` ghi nhãn, nhóm kịch bản và thời điểm cảnh báo của từng phương pháp. `demo_xu_ly.json` và `nhat_ky_xu_ly.sqlite` giữ bằng chứng của luồng xác nhận, hạn chế và khôi phục. Độ trễ là thời gian trên đồng hồ mô phỏng.

Các mốc, bộ đăng nhập giả lập và trạng thái thiết bị mới được dựng trong mã. Màn hình triển khai quy trình phòng thủ trên dữ liệu giả lập. Chức năng tái lập sử dụng lịch sử quyền, chính sách và thao tác hạn chế đúng tại thời điểm yêu cầu. Chỉ người vận hành mô phỏng ra quyết định hạn chế.
