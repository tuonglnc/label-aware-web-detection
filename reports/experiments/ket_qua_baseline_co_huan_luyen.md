# Kết quả baseline có huấn luyện (hồi quy logistic trên embedding MiniLM)

**Ngày:** 25/11/2026. Cấu hình và dự đoán đã khóa trước khi chạy: `cau_hinh_khoa_baseline_co_huan_luyen.md` (commit `1ef5eb9`). Số liệu đầy đủ: `src/artifacts/reports/supervised_baseline/supervised_baseline.json`. Chạy lại:

```bash
.venv/Scripts/python.exe -m src.analysis.supervised_baseline --output src/artifacts/reports/supervised_baseline
```

Không gọi LLM, không tốn chi phí API. Huấn luyện đúng 3.000 ví dụ của pool, đặc trưng là vector MiniLM 384 chiều đã dùng cho phần truy xuất.

## 1. Chọn tham số (chỉ trên validation)

| C | 0,01 | 0,1 | 1 | 10 | 100 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Macro-F1 validation | 0,627 | 0,704 | 0,826 | 0,844 | 0,851 |

Chọn **C = 100**. Lưu ý: giá trị tốt nhất nằm ở **mép lưới** và điểm còn tăng, nên có thể C lớn hơn cho kết quả nhỉnh hơn một chút. Lưới đã khóa trước nên không mở rộng sau khi xem kết quả.

## 2. Kết quả trên các tập test

| Tập | n | Baseline | B (LLM) | Chênh [CI 95%] | Chỉ baseline đúng / chỉ B đúng | p McNemar |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Test 1–300 | 300 | 0,883 | 0,881 | +0,002 [−0,040; +0,042] | 21 / 20 | 1,000 |
| Test 301–600 | 300 | 0,883 | 0,869 | +0,013 [−0,031; +0,058] | 26 / 22 | 0,665 |
| Test mới | 300 | 0,904 | 0,833 | +0,071 [+0,031; +0,113] | 31 / 11 | 0,003 |
| **Gộp 900** | 900 | **0,890** | 0,861 | **+0,029 [+0,003; +0,053]** | 78 / 53 | 0,036 |

Các mốc khác trên cùng tập: kNN (5 láng giềng, không huấn luyện) 0,742 / 0,780 / 0,747, gộp 0,756; A0 (zero-shot) 0,834 trên test 1–300 và 0,763 trên test mới. Baseline cao hơn kNN rất rõ (gộp +0,134, CI [+0,108; +0,162]).

FPR Normal của baseline: 28,0% (test 1–300), 24,0% (test 301–600), 14,0% (test mới), gộp 22,0%. Đây là mức thấp hơn B (khoảng 30–32% ở hai tập đầu).

F1 theo lớp của baseline trên 900 yêu cầu gộp: Normal 0,78; SQL Injection 0,83; Path Traversal 0,98; Code Injection 0,93; HTTP Response Splitting 0,92; OS Command Injection 0,90.

## 3. Đối chiếu với dự đoán đã khóa

| Dự đoán | Kết quả | Kết luận |
| --- | --- | --- |
| P1: Macro-F1 gộp nằm trong [0,75; 0,90] | 0,890 | Đúng (sát cận trên) |
| P2: baseline cao hơn kNN | +0,134, CI không chứa 0 | Đúng |
| P3: nếu baseline vượt B thì không kết luận "LLM không cần thiết" | Baseline ngang B ở 2/3 tập, cao hơn B ở tập mới | Điều kiện xảy ra một phần; xem mục 5 |

## 4. Mô tả thêm (không phải giả thuyết): bỏ Normal đáng ngờ khỏi tập đánh giá

| Tập | n còn lại | Baseline | B |
| --- | ---: | ---: | ---: |
| Test 1–300 | 285 | 0,904 | 0,927 |
| Test 301–600 | 286 | 0,885 | 0,910 |
| Test mới | 284 | 0,895 | 0,872 |

Khi bỏ các yêu cầu Normal bị bộ quy tắc đánh dấu, B cao hơn baseline ở hai trong ba tập, còn trên tập thứ ba thì ngược lại. Thứ hạng giữa baseline và B vì vậy **phụ thuộc vào việc có tính các nhãn Normal nghi sai hay không**.

## 5. Diễn giải và giới hạn

1. Một bộ phân loại có huấn luyện rất đơn giản, dùng cùng 3.000 ví dụ và cùng embedding, **ngang B ở hai tập và cao hơn B ở tập thứ ba**. Trên 900 yêu cầu gộp, chênh lệch +0,029 có ý nghĩa ở mức ranh giới (cận dưới CI +0,003, p McNemar 0,036). Bằng chứng này chỉ ở mức vừa phải: hiệu ứng không đồng đều giữa các tập, và phần lớn chênh lệch đến từ tập test mới, nơi B cũng thấp nhất (0,833).
2. Kết quả không cho phép nói "LLM có ví dụ (B) tốt hơn bộ phân loại có huấn luyện". Trong phạm vi này, kết luận trung thực là bộ phân loại huấn luyện sẵn **không kém, và có thể nhỉnh hơn**.
3. Một cách giải thích có thể (chưa kiểm chứng): nhãn Normal của SR-BH 2020 có nhiễu theo quy ước ổn định (nhiều yêu cầu Normal chứa payload do một công cụ quét sinh ra). Bộ phân loại huấn luyện học được quy ước đó (FPR Normal thấp hơn), còn LLM phán theo nội dung nên báo các yêu cầu này là tấn công. Mục 4 phù hợp với cách giải thích này nhưng chưa phải bằng chứng.
4. Giá trị của hướng LLM + ví dụ (không cần huấn luyện, đổi ví dụ là đổi được hành vi, có thể áp dụng cho lớp mới) không bị phủ nhận bởi kết quả này, nhưng cũng không được đo trong đề tài.

## 6. Hạn chế

- Một mô hình đơn giản và một loại đặc trưng; chưa thử mô hình khác hay tinh chỉnh BERT.
- C chọn trên một tập validation nhỏ (200) và nằm ở mép lưới.
- Pool chỉ có 3.000 ví dụ; huấn luyện trên toàn bộ dữ liệu có thể cho kết quả khác.
- Phép so sánh gộp 900 là phân tích đã đăng ký trước nhưng chỉ có một phép so sánh chính, nên không cần hiệu chỉnh Holm; vẫn cần đọc cùng kết quả từng tập.
- Nhãn nguồn có nhiễu như ở các thí nghiệm khác.

## 7. Ý nghĩa cho báo cáo

Cần thêm kết quả này vào Chương 4 (mục so sánh với bộ phân loại có huấn luyện), điều chỉnh phần kết luận và hạn chế ở Chương 5, và chuẩn bị câu trả lời cho câu hỏi "tại sao cần LLM". Chưa sửa file Word; việc đó cần quyết định của nhóm.
