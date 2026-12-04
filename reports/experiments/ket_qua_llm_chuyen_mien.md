# Kết quả: các phương án LLM trên CSIC 2010 và ECML/PKDD 2007

**Ngày:** 03/12/2026. Cấu hình và dự đoán ghi trước khi gọi LLM: `cau_hinh_khoa_llm_chuyen_mien.md` (chỉ được commit sau khi chạy, ngày 04/12/2026; SHA-256 `c51f0600…4d` của tệp được ghi trong `src/artifacts/runs_external/*/run_log.jsonl` trước lần gọi đầu). Số liệu đầy đủ: `src/artifacts/runs_external/analysis.json`. gpt-oss-20b, kho ví dụ SR-BH 2020, 300 yêu cầu mỗi bộ, mọi run coverage 1,000, không lỗi API. Sổ chi phí tăng từ 2,43 lên 2,93/4,5 USD (giá gấp đôi).

## CSIC 2010 (150 normal, 150 anomalous)

| Hệ thống | Macro-F1 (2 lớp) | Accuracy | Precision tấn công | Recall tấn công | F1 tấn công | Báo nhầm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A0 | 0,551 | 0,617 | 1,000 | 0,233 | 0,378 | 0,0% |
| B | 0,545 | 0,613 | 1,000 | 0,227 | 0,370 | 0,0% |
| C-kNN | 0,556 | 0,620 | 1,000 | 0,240 | 0,387 | 0,0% |
| C-LLM | 0,551 | 0,617 | 1,000 | 0,233 | 0,378 | 0,0% |
| Hồi quy logistic | 0,502 | 0,537 | 0,577 | 0,273 | 0,371 | 20,0% |
| kNN-5 | 0,628 | 0,630 | 0,651 | 0,560 | 0,602 | 30,0% |

So sánh macro-F1: B − A0 = −0,005 [−0,030; +0,017]; C-kNN − B = +0,011 [−0,014; +0,035]; C-LLM − B = +0,005 [−0,031; +0,040]; A0 − hồi quy logistic = +0,048 [−0,025; +0,122].

Quan sát sau khi chạy: A0 bỏ sót 115/150 yêu cầu anomalous, phần lớn là form gửi dữ liệu trông bình thường; chỉ 4/115 khớp bộ quy tắc payload của đề tài, trong khi 16/35 yêu cầu được phát hiện khớp. "Anomalous" của CSIC rộng hơn 5 loại tấn công trong câu lệnh.

## ECML/PKDD 2007 (75 yêu cầu mỗi lớp, 4 lớp)

| Hệ thống | Macro-F1 | Accuracy | F1 Normal | F1 SQLi | F1 Path Trav. | F1 OS Cmd | FPR Normal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A0 | 0,766 | 0,767 | 0,778 | 0,929 | 0,717 | 0,639 | 13,3% |
| B | 0,743 | 0,740 | 0,775 | 0,908 | 0,643 | 0,647 | 4,0% |
| C-kNN | 0,759 | 0,757 | 0,761 | 0,923 | 0,676 | 0,677 | 8,0% |
| C-LLM | 0,737 | 0,733 | 0,723 | 0,924 | 0,643 | 0,656 | 12,0% |
| Hồi quy logistic | 0,228 | 0,267 | 0,433 | 0,360 | 0,052 | 0,066 | 2,7% |
| kNN-5 | 0,301 | 0,280 | 0,448 | 0,429 | 0,157 | 0,175 | 21,3% |

So sánh macro-F1: B − A0 = −0,022 [−0,069; +0,024] (McNemar p = 0,33); C-kNN − B = +0,016 [−0,025; +0,057] (p = 0,52); C-LLM − B = −0,006 [−0,045; +0,030] (p = 0,86); A0 − hồi quy logistic = +0,538 [+0,470; +0,598] (p < 0,001).

## Đối chiếu với dự đoán ghi trước

| Dự đoán | Kết quả |
| --- | --- |
| H1: A0 cao hơn hồi quy logistic trên ECML | Đúng (0,766 so với 0,228) |
| H2: B không cao hơn A0 có ý nghĩa trên cả hai bộ | Đúng (−0,005 và −0,022) |
| H3: C không cao hơn B có ý nghĩa | Đúng |

## Đọc kết quả

1. Trên ECML/PKDD 2007, LLM **không cần ví dụ** chuyển miền tốt hơn rất nhiều so với hai bộ phân loại trên embedding. Một cách giải thích có thể (chưa kiểm chứng riêng): LLM đọc trực tiếp chuỗi payload, còn embedding bị chi phối bởi URL và tham số ngẫu nhiên.
2. Trên CSIC 2010, LLM không báo nhầm yêu cầu normal nào nhưng chỉ phát hiện khoảng 23% yêu cầu anomalous; về macro-F1 không hơn kNN.
3. Ví dụ lấy từ SR-BH (B) và xếp hạng lại (C) **không cải thiện** so với không có ví dụ trên cả hai bộ.
4. Giới hạn: 300 yêu cầu mỗi bộ, một mô hình, một lần chạy; tệp khóa chỉ được commit sau khi chạy; CSIC chỉ có nhãn nhị phân; ECML đã ẩn danh; dữ liệu từ bản sao công khai.

## Chạy lại

Chạy từ thư mục gốc repo. Cần dữ liệu thô của hai bộ (xem `ket_qua_csic2010.md`, `ket_qua_ecml_pkdd.md`) và `src/artifacts/retrieval/minilm/pool_vectors.npy`.

```bash
python src/artifacts/runs_external/code/ext_sample.py csic        # lấy mẫu 300 yêu cầu (seed 42); tương tự với ecml
python src/artifacts/runs_external/code/ext_run.py prepare csic   # mã hóa và dựng neighbors, không gọi API
python src/artifacts/runs_external/code/ext_run.py run csic       # gọi API (khoảng 1.200 lượt mỗi bộ), qua chốt ngân sách
python src/artifacts/runs_external/code/ext_analyze.py            # tính lại analysis.json, không gọi API
```

Kiểm tra tệp khóa không bị sửa sau khi chạy: mã SHA-256 của `cau_hinh_khoa_llm_chuyen_mien.md` phải bằng `lock_sha256` trong `src/artifacts/runs_external/*/run_log.jsonl`.
