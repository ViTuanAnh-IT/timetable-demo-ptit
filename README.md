# Tool tạo thời khóa biểu từ trang Đăng ký học phần

Nhập mã môn và mã nhóm trên terminal, tool tự lọc trên trang đăng ký, in thông tin lớp
và tạo file `demo thời khóa biểu.pdf` (mỗi trang là một tuần) để so sánh, chọn lịch học.

Tool **chỉ lọc và đọc bảng**, không bấm chọn hay đăng ký môn nào.

## Yêu cầu

- Python 3.8 trở lên
- Thư viện `playwright`, `reportlab`
- Tài khoản truy cập được trang đăng ký môn học
- Font Arial (có sẵn trên Windows, macOS) hoặc DejaVu (Linux)

## Cài đặt

```bash
pip install playwright reportlab
playwright install chromium
```

## Cách dùng

```bash
python tkb.py
```

1. Lần đầu, dán địa chỉ trang đăng ký môn học khi được hỏi.
2. Đăng nhập trong cửa sổ trình duyệt vừa mở, vào trang **Đăng ký môn học**.
   Nếu terminal đang chờ, quay lại và nhấn Enter.
3. Nhập một hoặc nhiều môn theo dạng `MÃ-NHÓM`, cách nhau bằng dấu cách hoặc dấu phẩy:

   ```
   > BAS1122-01 INT13162-07
   ```

4. Tạo xong, file PDF **tự động mở** bằng trình xem PDF mặc định.
5. Gõ `thoat` để kết thúc.

Có thể chọn sẵn tổ bằng dạng `MÃ-NHÓM-TỔ`. Nếu nhóm có nhiều tổ mà bạn không ghi, tool sẽ hỏi.

Muốn đổi địa chỉ trang: chạy `python tkb.py <địa-chỉ-mới>` hoặc xóa file `tkb_url.txt`.

## Kết quả

- **Terminal:** tên môn, số tín chỉ, lớp, số chỗ còn lại, thời khóa biểu, tổng tín chỉ
  và cảnh báo trùng lịch.
- **PDF:** khổ A3 ngang, từ tuần có buổi học đầu tiên đến tuần cuối cùng.
  Ô trùng lịch được tô vàng. File cũ bị ghi đè mỗi lần chạy (đóng file đang mở trước khi chạy lại).
- Chỉ tạo PDF khi tìm được **đủ tất cả** các môn đã nhập.

## Khung giờ

| Tiết | Giờ bắt đầu |
|------|-------------|
| 1 – 16 | 07:00 – 22:00, mỗi tiết cách nhau 1 giờ |
| 17 – 20 | 22:06, 22:12, 22:18, 22:24 |

Giờ kết thúc: tiết 1–15 là phút :50 của giờ đó. Với tiết 16–19, tool **tạm lấy** giờ bắt đầu
của tiết kế tiếp, tiết 20 tạm tính 22:30. Hãy đối chiếu với quy định của trường.

Buổi ghi `(TH)` (thực hành) được hiển thị giống buổi học thường trong PDF.

## Trang bị mất dữ liệu

Thỉnh thoảng trang web không hiện môn nào. Khi không thấy kết quả cho một môn, tool **tự tải lại
trang (F5)** rồi tìm lại một lần, bạn không cần làm gì.

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|------------|------------|
| `Chưa thấy bảng môn học` | Đăng nhập, mở đúng trang đăng ký rồi nhấn Enter |
| `Không tìm thấy` | Tool đã tự F5 và thử lại. Kiểm tra mã, nhóm và ô **Điều kiện lọc** trên web |
| `Không ghi được PDF` | Đóng file PDF đang mở rồi chạy lại |
| `Không tự mở được file PDF` | Tự mở file `demo thời khóa biểu.pdf` trong thư mục của tool |
| `CẢNH BÁO: ... chỉ đọc được ...` | Có dòng lịch tool chưa hiểu, PDF sẽ thiếu. Đối chiếu trên web |

Nếu vẫn không đọc được bảng, gõ `q` để lưu `loi_trang.html` phục vụ việc sửa lỗi.

## Bảo mật: không chia sẻ các file sinh ra khi chạy

| File / thư mục | Nội dung |
|----------------|----------|
| `tkb_browser_profile/` | **Phiên đăng nhập của bạn** (cookie, dữ liệu trình duyệt) |
| `loi_trang.html` | Nội dung trang, có thể chứa họ tên, mã sinh viên |
| `tkb_url.txt` | Địa chỉ trang đăng ký |
| `demo thời khóa biểu.pdf` | Lịch học bạn đã chọn |

Khi gửi cho người khác, chỉ cần gửi `tkb.py` và `README.md`. Nếu dùng Git, thêm vào `.gitignore`:

```
tkb_browser_profile/
loi_trang.html
tkb_url.txt
*.pdf
```
