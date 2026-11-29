# Khóa cấu hình baseline có huấn luyện (hồi quy logistic trên embedding) trước khi chạy

**Ngày khóa:** 25/11/2026.
**Mốc code:** commit chứa file này. Nguồn chuẩn là commit git.

File này được viết **trước** khi có bất kỳ dự đoán nào của baseline này trên các tập test. Từ mốc này không sửa mô hình, lưới tham số, đặc trưng hay cách so sánh. Nếu buộc phải sửa lỗi thì chạy lại vào thư mục output mới và ghi rõ trong báo cáo.

## 1. Vì sao có thí nghiệm này

Các phương án của đề tài đều dùng LLM mà không huấn luyện. Câu hỏi phản biện hiển nhiên là: với 3.000 ví dụ có nhãn trong pool, một bộ phân loại **có huấn luyện** rất đơn giản có làm tốt hơn không, và LLM có cần thiết không. Hiện chỉ có kNN (không huấn luyện) làm mốc không dùng LLM (Macro-F1 0,742 trên test 1–300).

Thí nghiệm này không nhằm chứng minh LLM tốt hơn. Nó đo thẳng khoảng cách giữa hướng "LLM + ví dụ" và hướng "huấn luyện một bộ phân loại nhỏ trên cùng dữ liệu", để báo cáo trả lời được câu hỏi trên bằng số.

## 2. Phương pháp (cố định)

- **Dữ liệu huấn luyện:** đúng 3.000 ví dụ của pool (500 mỗi lớp), cùng nguồn mà các phương án LLM lấy ví dụ. Không dùng thêm dữ liệu nào khác.
- **Đặc trưng:** vector embedding all-MiniLM-L6-v2 của từng request, cùng `embedding_view` và cùng cấu hình encoder như phần truy xuất (đọc tối đa 256 token, vector 384 chiều, chuẩn hóa độ dài 1). Vector của pool lấy từ `src/artifacts/retrieval/minilm/pool_vectors.npy`.
- **Mô hình:** hồi quy logistic đa lớp (scikit-learn, L2, `lbfgs`, `max_iter` = 2000, `random_state` = 42, không dùng trọng số lớp).
- **Tham số duy nhất được chọn:** hệ số điều chuẩn `C` trong lưới {0,01; 0,1; 1; 10; 100}, chọn theo Macro-F1 trên tập **validation** (200 yêu cầu). Khi hòa chọn `C` nhỏ hơn. Không chọn gì trên tập test.
- Sau khi chọn `C`, huấn luyện lại trên toàn bộ pool (không gộp validation) và đánh giá trên test 1–300, test 301–600 và test mới (300). Không có bước nào nhìn nhãn của các tập test.
- Không dùng TF-IDF, không dùng LLM, không gọi API, chi phí 0 USD.

## 3. So sánh và tiêu chí (ghi trước khi có dữ liệu)

Phép so sánh chính: **baseline có huấn luyện so với B** (4 ví dụ giống nhất, gpt-oss-20b) trên cùng các yêu cầu, Macro-F1, CI 95% bootstrap ghép cặp (2.000 lần, seed 42) và McNemar, đúng như `src/analysis/compare.py`, trên 900 yêu cầu gộp (test 1–300, test 301–600, test mới) và riêng từng tập.

Dự đoán ghi trước (kết quả được báo cáo dù đúng hay sai):

1. **P1:** Macro-F1 của baseline trên 900 yêu cầu gộp nằm trong khoảng [0,75; 0,90]. Không dự đoán hướng so với B.
2. **P2:** baseline cao hơn kNN (5 láng giềng, không huấn luyện) trên cùng tập, vì được học ranh giới giữa các lớp thay vì chỉ bỏ phiếu láng giềng.
3. **P3:** nếu baseline vượt B, không kết luận "LLM không cần thiết". Báo cáo chỉ ghi rằng đề tài nghiên cứu cách chọn ví dụ khi dùng LLM mà không huấn luyện, trong phạm vi một bộ dữ liệu và 3.000 ví dụ.

Báo cáo cũng ghi thêm (mô tả, không phải giả thuyết): kết quả khi bỏ các yêu cầu Normal đáng ngờ (`SUSPICIOUS_RULES`) khỏi tập đánh giá, và so với A0 (zero-shot) cùng tập.

## 4. Các run

| Bước | Tập | Số yêu cầu | Ghi chú |
| --- | --- | ---: | --- |
| Chọn `C` | validation | 200 | chỉ để chọn `C`, không dùng gì khác |
| Đánh giá | test 1–300 | 300 | so với `runs/test/B_k4` |
| Đánh giá | test 301–600 | 300 | so với `runs/test_301_600/B_k4` |
| Đánh giá | test mới | 300 | so với `runs/test_fresh/B_k4` |

## 5. Hạn chế đã biết

- Một mô hình đơn giản trên một loại đặc trưng. Kết quả không đại diện cho mọi bộ phân loại có huấn luyện (ví dụ mô hình tinh chỉnh từ BERT hay Random Forest trên đặc trưng thủ công).
- Pool chỉ có 3.000 ví dụ; bộ phân loại có huấn luyện trên toàn bộ 466.267 yêu cầu có thể cho kết quả khác.
- Nhãn nguồn có nhiễu như ở các thí nghiệm khác, nên Macro-F1 tuyệt đối bị kéo thấp bất kể phương pháp.
