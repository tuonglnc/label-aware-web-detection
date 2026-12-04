# Khóa cấu hình: chạy các phương án LLM trên CSIC 2010 và ECML/PKDD 2007

**Ngày khóa:** 03/12/2026. Viết **trước** khi có bất kỳ lời gọi LLM nào trên hai bộ này. Tệp chưa được commit (nhóm chưa muốn đưa vào repo), nên mốc thời gian chỉ được ghi bằng mã băm SHA-256 của tệp trong nhật ký chạy; đây là bằng chứng yếu hơn commit.

**Đã biết trước khi khóa:** hồi quy logistic và kNN học trên SR-BH 2020 cho kết quả kém trên cả hai bộ (`ket_qua_csic2010.md`, `ket_qua_ecml_pkdd.md`, trên nhánh riêng).

## 1. Câu hỏi

Khi chỉ có kho ví dụ SR-BH 2020 (không có ví dụ của bộ đích), LLM phân loại được đến đâu trên hai bộ khác, và việc đưa ví dụ (B) hay xếp hạng lại theo nhãn dự đoán (C) có giúp so với không có ví dụ (A0) không?

## 2. Dữ liệu (cố định, seed 42)

- **CSIC 2010:** 300 yêu cầu = 150 normal + 150 anomalous, lấy ngẫu nhiên từ `normalTrafficTest` và `anomalousTrafficTest`; cách dựng `request_text` giữ nguyên như `src/analysis/csic_2010_eval.py`.
- **ECML/PKDD 2007:** 300 yêu cầu = 75 mỗi lớp trong 4 lớp chung (Normal, SQL Injection, Path Traversal, OS Command Injection), lấy ngẫu nhiên từ tập đơn nhãn; cách dựng `request_text` và ánh xạ nhãn giữ nguyên như `src/analysis/ecml_pkdd_eval.py`.

## 3. Phương án (không đổi gì so với thí nghiệm chính)

A0, B, C-kNN và C-LLM (prior từ A0), đúng cấu hình trong `src/configs/experiments/`: gpt-oss-20b, temperature 0, reasoning_effort low, 30 ứng viên, 4 ví dụ, λ = 0,1, kNN k = 5, ví dụ cắt 500 ký tự, cùng câu lệnh 6 lớp. Kho ví dụ là pool SR-BH 2020. Không dùng yêu cầu nào của bộ đích làm ví dụ hay để chọn tham số.

Đối chứng không dùng LLM trên đúng 300 yêu cầu đó: hồi quy logistic (C = 100) và kNN-5.

## 4. Chỉ số và so sánh

- CSIC: gộp 5 lớp tấn công thành "tấn công"; F1 lớp tấn công, accuracy (tập cân bằng), recall, tỷ lệ báo nhầm.
- ECML: Macro-F1 trên 4 lớp chung; dự đoán ra lớp ngoài 4 lớp hoặc lỗi tính là sai.
- So sánh ghép cặp trên cùng yêu cầu: bootstrap 2.000 lần (seed 42) và McNemar cho B so với A0, C-kNN so với B, C-LLM so với B.

## 5. Dự đoán ghi trước (báo cáo dù đúng hay sai)

1. **H1:** LLM không ví dụ (A0) cho kết quả cao hơn hồi quy logistic trên ECML (Macro-F1), vì LLM đọc trực tiếp nội dung payload.
2. **H2:** B không cao hơn A0 có ý nghĩa thống kê trên cả hai bộ, vì ví dụ đến từ miền khác.
3. **H3:** C-kNN và C-LLM không cao hơn B có ý nghĩa thống kê.

## 6. Giới hạn biết trước

Mỗi bộ chỉ 300 yêu cầu, một mô hình, mỗi phương án chạy một lần; CSIC không có nhãn loại tấn công; ECML đã ẩn danh URL và tham số; hai bộ lấy từ bản sao công khai trên GitHub. Chi phí dự kiến khoảng 2.400 lượt gọi, đi qua chốt ngân sách `src/configs/llm/budget.json`.
