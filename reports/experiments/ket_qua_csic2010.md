# Kết quả kiểm tra tổng quát trên CSIC 2010 (học trên SR-BH 2020)

**Ngày:** 26/11/2026. Số liệu đầy đủ: `src/artifacts/reports/csic_2010_eval/csic_2010_eval.json`. Chạy lại (không gọi LLM/API, chạy CPU khoảng 20 phút):

```bash
python -m src.analysis.csic_2010_eval
```

Cần có trước: 3 file CSIC thô ở `src/data/raw/csic_2010/` (mirror GitHub `msudol/Web-Application-Attack-Datasets`, commit `424c6e1c`, thư mục `OriginalDataSets/csic_2010`; sha256 khớp `src/artifacts/data/csic_2010/summary.json`), `src/data/processed/sr_bh_v1/` và `src/artifacts/retrieval/minilm/pool_vectors.npy`.

## 1. Thiết lập

| Mục | Giá trị |
| --- | --- |
| Dữ liệu học | Pool SR-BH 2020: 3.000 request, 6 lớp (500/lớp). Không dùng request CSIC nào để học hay chọn tham số. |
| Dữ liệu đánh giá | CSIC 2010, hai file test gốc: `normalTrafficTest` (36.000 normal) và `anomalousTrafficTest` (25.065 anomalous). Lấy mẫu ngẫu nhiên **10% mỗi file** (seed 42): **3.600 normal + 2.506 attack = 6.106 request**, giữ nguyên tỷ lệ 59/41. |
| Biểu diễn | Embedding MiniLM `all-MiniLM-L6-v2` (256 token), `embedding_view` như pipeline chính. |
| Mô hình 1 | Hồi quy logistic (như baseline có huấn luyện). C chọn trên validation SR-BH: **C = 100** (trùng kết quả của `supervised_baseline.py`). |
| Mô hình 2 | kNN 5 láng giềng gần nhất trong pool SR-BH, bỏ phiếu có trọng số. |
| Gộp nhãn | Dự đoán NORMAL → normal; 5 lớp tấn công → attack. Nhãn CSIC: NORMAL → normal, ANOMALOUS → attack. |

**Vì sao lấy mẫu 10%?** Mã hóa MiniLM trên CPU chỉ khoảng 6 request/giây; toàn bộ 61.065 request mất khoảng 3 giờ. Mẫu 6.106 request cho khoảng tin cậy 95% hẹp (khoảng ±0,02, xem bảng dưới). Chạy toàn bộ: `--sample-fraction 1`.

**Đưa CSIC về cùng khuôn với SR-BH.** Dữ liệu SR-BH lưu mỗi request dưới dạng JSON `{method, uri, protocol, headers, body}`, trong đó `headers` là dict gồm đúng 11 header cố định (`src/configs/data.json`). CSIC được đưa về y hệt khuôn đó: tra 11 tên header (không phân biệt hoa thường), header không có thì để rỗng (Referer, Origin, DNT); bỏ 4 header SR-BH không có cột (Pragma, Cache-control, Accept-Charset, Content-Length). `uri` và `body` giữ **nguyên văn**, không decode và không cắt `http://localhost:8080`, để không "chỉnh" dữ liệu theo kết quả.

## 2. Kết quả (6.106 request CSIC)

| Mô hình | Precision (attack) | Recall (attack) | F1 (attack) [CI 95%] | Accuracy [CI 95%] | Tỷ lệ báo động nhầm | ROC-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hồi quy logistic | 0,527 | 0,277 | 0,363 [0,343; 0,381] | 0,601 [0,588; 0,614] | 17,3% | 0,648 |
| kNN (k = 5) | 0,568 | 0,572 | 0,570 [0,553; 0,586] | 0,646 [0,634; 0,658] | 30,3% | 0,653 |
| Mốc: luôn đoán attack | 0,410 | 1,000 | 0,582 | 0,410 | 100% | 0,5 |
| Mốc: luôn đoán normal | – | 0,000 | 0,000 | 0,590 | 0% | 0,5 |

ROC-AUC dùng điểm "khả năng là tấn công" (logistic: 1 − P(NORMAL); kNN: tỷ lệ phiếu của các lớp tấn công), không phụ thuộc ngưỡng.

Ma trận nhầm lẫn (dòng = nhãn thật, cột = dự đoán):

| Hồi quy logistic | đoán normal | đoán attack |
| --- | ---: | ---: |
| normal (3.600) | 2.978 | 622 |
| attack (2.506) | 1.812 | 694 |

| kNN (k = 5) | đoán normal | đoán attack |
| --- | ---: | ---: |
| normal (3.600) | 2.510 | 1.090 |
| attack (2.506) | 1.072 | 1.434 |

Lớp SR-BH mà mô hình gán cho request CSIC (chỉ để mô tả, không phải ground truth):

| | Logistic: CSIC normal | Logistic: CSIC attack | kNN: CSIC normal | kNN: CSIC attack |
| --- | ---: | ---: | ---: | ---: |
| NORMAL | 2.978 | 1.812 | 2.510 | 1.072 |
| CODE_INJECTION | 453 | 447 | 2 | 51 |
| PATH_TRAVERSAL | 135 | 154 | 59 | 33 |
| SQL_INJECTION | 15 | 61 | 2 | 9 |
| OS_COMMAND_INJECTION | 8 | 23 | 680 | 748 |
| HTTP_RESPONSE_SPLITTING | 11 | 9 | 347 | 593 |

## 3. Đọc kết quả

1. **Mô hình chuyển sang CSIC kém.** ROC-AUC chỉ khoảng 0,65 với cả hai mô hình (0,5 là đoán ngẫu nhiên). Trên SR-BH, cùng embedding và cùng kiểu mô hình đạt macro-F1 6 lớp khoảng 0,89 (logistic) và 0,76 (kNN) trên 900 request test (theo `supervised_baseline.json`). Nói thẳng: kết quả này **không** chứng minh được mô hình tổng quát tốt sang một ứng dụng web khác; nó cho thấy giới hạn.
2. **Hồi quy logistic thận trọng quá mức:** chỉ bắt được 28% request tấn công. Accuracy 0,601 gần như bằng mốc "luôn đoán normal" (0,590).
3. **kNN cân bằng hơn** (recall 57%) nhưng báo động nhầm 30% request bình thường, và F1 attack (0,570) không vượt mốc "luôn đoán attack" (0,582). Accuracy 0,646 vượt mốc 0,590 không nhiều.
4. **Lớp được gán gần như không liên quan đến nội dung tấn công.** CSIC normal và CSIC attack nhận phân bố lớp SR-BH tương tự nhau (logistic: CODE_INJECTION ~450 cho cả hai; kNN: OS_COMMAND_INJECTION ~700 cho cả hai). Tức là mô hình đang phản ứng với "kiểu" request của CSIC, chưa phải với payload.

**Một dấu hiệu lệch miền (quan sát sau khi chạy, không dùng để chỉnh mô hình).** Độ tương đồng cosine trung bình giữa một request CSIC và láng giềng gần nhất trong pool chỉ là 0,67. Ví dụ: request bình thường `http://localhost:8080/tienda1/global/titulo.jsp` có láng giềng gần nhất (cos 0,70) là một request HTTP Response Splitting của SR-BH với uri `/any%3F%0D%0ASet-cookie...`, gần như không giống về nội dung. Phần đầu chung (header Accept, Connection, Cookie JSESSIONID…) và URI tuyệt đối kiểu Tây Ban Nha của CSIC khác hẳn trang WordPress của SR-BH, nên khoảng cách embedding bị chi phối bởi phần "khung" thay vì phần payload.

## 4. Hạn chế (cần nói rõ khi bảo vệ)

- **Lệch miền lớn:** SR-BH là một site WordPress/PHP (2020), CSIC là cửa hàng Java `tienda1` tiếng Tây Ban Nha (2010), khác URL, tên tham số, cookie và bộ header. Mô hình chỉ học 3.000 request của một ứng dụng.
- **Chỉ có nhãn nhị phân:** CSIC chỉ ghi NORMAL/ANOMALOUS. Không đánh giá được việc phân loại đúng loại tấn công (6 lớp), chỉ đánh giá phát hiện attack-vs-normal.
- **"Anomalous" của CSIC rộng hơn 5 lớp của SR-BH:** ngoài SQLi, XSS, CRLF…, CSIC còn có request "bất thường" như giá trị tham số sai kiểu, thao tác tham số, truy cập file ẩn. XSS không có trong 6 lớp đã học. Một phần recall thấp là do mô hình chưa từng thấy các kiểu này.
- **Sàng lọc theo mẫu (regex SQL/XSS) trong `src/preprocessing/csic_2010.py` chỉ là công cụ phân tích, không phải ground truth loại tấn công**, nên không dùng để tạo nhãn con cho CSIC.
- **Lấy mẫu 10%:** sai số lấy mẫu thể hiện qua CI 95% (khoảng ±0,02); chưa chạy toàn bộ 61.065 request.
- **Không thử biến thể biểu diễn** (ví dụ bỏ `http://localhost:8080`, bỏ Cookie) vì chọn biến thể sau khi nhìn kết quả CSIC là "chỉnh theo tập test". Nếu muốn thử, cần khóa cấu hình trước và nói rõ là phân tích bổ sung.

## 5. Ý nghĩa cho báo cáo

Nên trình bày đây là **phép kiểm tra chuyển miền có kết quả âm**: không có dữ liệu CSIC khi học, mô hình gần như không phát hiện tốt hơn mốc đơn giản (ROC-AUC ≈ 0,65). Điều này củng cố một kết luận trung thực: kết quả cao trên SR-BH gắn với ứng dụng web đã học; muốn dùng cho ứng dụng khác cần có ví dụ có nhãn của chính ứng dụng đó trong pool (đúng tinh thần của phương pháp truy xuất ví dụ) hoặc huấn luyện lại.
