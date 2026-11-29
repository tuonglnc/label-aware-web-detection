# Kết quả rà thủ công 36 yêu cầu Normal đáng ngờ

**Ngày:** 29/11/2026. Hai thành viên rà độc lập theo `huong_dan_ra_soat_36.md`, chỉ dựa trên nội dung yêu cầu, không xem dự đoán của mô hình.

- Phiếu của Lê Nguyễn Cát Tường: `katun_phieu_ra_soat_36.csv` (bản Excel: `katun_phieu_ra_soat_36.xlsx`).
- Phiếu của Phạm Thủy Tiên: `tien_phieu_ra_soat_36.xlsx`.

## Kết quả

| | C (có mã tấn công) | K (bình thường) | ? (chưa chắc) |
| --- | ---: | ---: | ---: |
| Phạm Thủy Tiên | 33 | 0 | 3 |
| Lê Nguyễn Cát Tường | 32 | 0 | 4 |

- **Đồng ý 35/36** yêu cầu; hệ số kappa của Cohen 0,84.
- **Cả hai cùng đánh giá C: 32 yêu cầu.** Loại: chèn lệnh hệ điều hành (`;cat /etc/passwd;`, `sleep(15)`, Shellshock `() { :;};`) chiếm phần lớn; ngoài ra 3 đường dẫn ngược kiểu Windows (`c:\`), 1 thẻ script (XSS), 1 chèn `Set-cookie:` vào đường dẫn.
- **Không yêu cầu nào bị đánh giá là bình thường (K).** Bộ quy tắc không đánh dấu nhầm yêu cầu bình thường nào trong 36 trường hợp.
- **Bốn yêu cầu chưa chắc** (STT 1, 28, 34, 35) có cùng dạng: chuỗi `/etc/passwd` nằm như một đoạn đường dẫn, không kèm lệnh nối hay `../`. Cả hai cùng đánh "?" ở STT 1, 34, 35. Chỗ bất đồng duy nhất là STT 28: Tiên đánh C, Cát Tường đánh "?". Lưu ý: STT 28 có cùng dạng với ba yêu cầu kia.

## Ý nghĩa cho báo cáo

- Mục 4.8 và phần hạn chế ở Chương 5 đã cập nhật: thay câu "chưa được xác nhận" bằng mô tả việc hai thành viên đã rà, kèm số liệu trên.
- Vẫn giữ giới hạn: việc rà do thành viên nhóm thực hiện, **chưa có chuyên gia bảo mật xác nhận**; bộ quy tắc được viết sau khi xem lỗi của B; 139 ví dụ Normal đáng ngờ trong pool chưa được rà.
- Bảng "bỏ Normal đáng ngờ" (mục 4.8) vẫn tính với cả 36 yêu cầu. Chưa tính lại riêng khi chỉ bỏ 32 yêu cầu được cả hai xác nhận; nếu cần, có thể chạy lại `src/analysis/label_noise.py` với danh sách này.
