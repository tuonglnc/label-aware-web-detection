# Đánh giá độc lập trên ECML/PKDD 2007 (chuyển miền)

**Ngày:** 26/11/2026. Không gọi LLM, không gọi API; mọi bước chạy cục bộ. Số liệu đầy đủ: `src/artifacts/reports/ecml_pkdd_eval/ecml_pkdd_eval.json`. Chạy lại:

```bash
python -m src.analysis.ecml_pkdd_eval
```

**Tóm tắt:** mô hình học trên SR-BH **không tổng quát được** sang ECML/PKDD 2007. Trên 4 lớp chung, macro-F1 chỉ đạt 0,32 (hồi quy logistic) và 0,34 (kNN). Trên tập test SR-BH, hai con số này là 0,89 và 0,76. Kết quả chỉ nhỉnh hơn mốc "đoán toàn NORMAL" (0,23) và "đoán ngẫu nhiên theo tỉ lệ lớp" (0,25). Đây là kết quả âm, cần ghi trung thực trong báo cáo.

## 1. Nguồn dữ liệu

- Trang gốc của cuộc thi (`http://www.lirmm.fr/pkdd2007-challenge/Donnees/index.html`) chuyển sang https rồi trả về **HTTP 500**. Wayback Machine không có snapshot của trang Donnees (API `wayback/available` trả rỗng), còn chỉ mục CDX trả về 429 (quá nhiều yêu cầu).
- Nguồn đã dùng: repo GitHub `msudol/Web-Application-Attack-Datasets` (giấy phép GPL-3.0). Theo commit `fb9abf4` (28/04/2020), repo này sao lại từ `gitlab.fing.edu.uy/gsi/web-application-attacks-datasets`. File dùng là `OriginalDataSets/ecml_pkdd/learning_dataset_xml.zip`:
  - zip: 19.954.936 byte, sha256 `4db6082609031aa5fc3f0bb29385040e2af08940b2ac64859a0f267358cab5dc`
  - `learning_dataset.xml`: 106.610.653 byte, sha256 `9c058f33049f16c08449948266b5ce7733c232a64e34b436fdf6f1be076a4ecb`
- Tải về và giải nén vào `src/data/raw/ecml_pkdd_2007/` (thư mục này bị gitignore, không commit):

```bash
curl -L -o src/data/raw/ecml_pkdd_2007/learning_dataset_xml.zip https://raw.githubusercontent.com/msudol/Web-Application-Attack-Datasets/master/OriginalDataSets/ecml_pkdd/learning_dataset_xml.zip
```

- Kiểm tra tính xác thực: file có 50.116 mẫu, trong đó 35.006 Valid và 15.110 tấn công, **khớp đúng** số liệu công bố của bộ dữ liệu. Đây là *learning set* có nhãn đầy đủ. Chúng tôi không dùng nó để huấn luyện, nên không cần tới test set của cuộc thi.

## 2. Cách chọn mẫu và ánh xạ nhãn

Mỗi mẫu XML có ngữ cảnh (`reqContext`), nhãn (`class/type`, `inContext`, `attackIntervall`) và request (method, protocol, uri, query, headers, body).

| ECML/PKDD 2007 | Nhãn dự án | Số mẫu giữ |
| --- | --- | ---: |
| Valid | NORMAL | 35.006 |
| SqlInjection | SQL_INJECTION | 2.015 |
| PathTransversal | PATH_TRAVERSAL | 2.262 |
| OsCommanding | OS_COMMAND_INJECTION | 2.254 |
| **Tổng** | | **41.537** |

- **Bỏ** các mẫu đơn nhãn không có lớp tương ứng trong dự án: XSS 1.825, LdapInjection 2.279, XPathInjection 2.279, SSI 16.
- **Bỏ** 2.180 mẫu mang 2 nhãn (phần lớn là SSI kèm một lớp khác), cho giống giao thức đơn nhãn của SR-BH.
- Hai lớp CODE_INJECTION và HTTP_RESPONSE_SPLITTING của dự án không có trong ECML, nên metric chỉ tính trên 4 lớp chung.
- Trong 6.531 mẫu tấn công được giữ, 1.240 mẫu có `inContext = FALSE`, tức tấn công không hợp với ngữ cảnh máy chủ. Các mẫu này vẫn giữ nhãn loại tấn công, vì đề bài phân loại theo payload.

**Dựng `request_text`:** dùng đúng dạng JSON canonical của `src.preprocessing.prepare.build_request` (`json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",", ":"))`) với các khóa `method`, `uri`, `protocol`, `headers`, `body`:
- `uri` = đường dẫn + `?` + query (nếu có), giống cột `request_http_request` của SR-BH.
- `headers` = đúng **11 header** mà SR-BH giữ (Host, User-Agent, Referer, Origin, Cookie, Content-Type, Accept, Accept-Language, Accept-Encoding, DNT, Connection). Header thiếu để chuỗi rỗng; tên header so khớp không phân biệt hoa thường; header lặp tên thì nối bằng `, `. Các header khác của ECML (Via, Warning, Authorization, …) bị bỏ, vì mô hình chưa từng thấy chúng. Kiểm tra theo `attackIntervall`: mọi payload nằm ở header đều thuộc Cookie, User-Agent, Accept-Encoding hoặc Accept-Language, tức nằm trong 11 header được giữ, nên **không mất payload nào**.
- Không decode, không sửa payload. 41.537 `request_text` đều khác nhau.

## 3. Mô hình (không học gì từ ECML)

- **Embedding:** `sentence-transformers/all-MiniLM-L6-v2`, max 256 token, qua `embedding_view` (giống hệt pipeline chính).
- **Hồi quy logistic:** huấn luyện trên pool SR-BH (3.000 vector, 500 mỗi lớp, từ `pool_vectors.npy`/`pool_meta.jsonl`) y hệt `supervised_baseline.py`. `C` chọn trên validation SR-BH bằng cùng lưới {0,01; 0,1; 1; 10; 100} và ra **C = 100**, khớp lần chạy baseline gốc.
- **kNN:** k = 5 láng giềng trong cùng pool, trọng số = cosine (`src.retrieval.knn.knn_vote`).
- Mỗi mô hình có hai cách dự đoán:
  - **"4 lớp"**: chỉ chọn trong 4 nhãn chung. Với LR, lấy argmax xác suất trên 4 lớp này; với kNN, chỉ truy xuất láng giềng thuộc 4 lớp. Đây là kết quả chính.
  - **"6 lớp"**: dự đoán như khi huấn luyện. Dự đoán CODE_INJECTION hoặc HTTP_RESPONSE_SPLITTING bị tính là sai.

## 4. Kết quả (n = 41.537)

| Hệ thống | Macro-F1 | Accuracy | F1 NORMAL | F1 SQLi | F1 Path Trav. | F1 OS Cmd | Normal bị báo động |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **LR, 4 lớp** | **0,320** | 0,763 | 0,870 | 0,322 | 0,054 | 0,036 | 11,7% |
| **kNN-5, 4 lớp** | **0,339** | 0,571 | 0,736 | 0,453 | 0,117 | 0,048 | 36,3% |
| LR, 6 lớp | 0,285 | 0,577 | 0,752 | 0,311 | 0,044 | 0,033 | 8,0% (+25,4% đoán ra 2 lớp lạ) |
| kNN-5, 6 lớp | 0,295 | 0,439 | 0,631 | 0,416 | 0,087 | 0,045 | 29,1% (+21,9% đoán ra 2 lớp lạ) |
| *Mốc: đoán toàn NORMAL* | *0,229* | | | | | | |
| *Mốc: ngẫu nhiên theo tỉ lệ lớp (kỳ vọng)* | *0,250* | | | | | | |
| *Tham chiếu: test SR-BH 900 câu, 6 lớp (LR / kNN)* | *0,890 / 0,756* | | | | | | |

- **LR so với kNN (4 lớp):** macro-F1 chênh −0,018, CI 95% bootstrap [−0,026; −0,011]. kNN nhỉnh hơn về macro-F1 nhưng báo động nhầm Normal gấp ba lần. LR đúng nhiều câu hơn hẳn (McNemar: 10.543 câu chỉ LR đúng so với 2.602 câu chỉ kNN đúng, p ≈ 0), vì phần lớn tập là Normal.
- **Chỉ hỏi "có phải tấn công không"** (tỉ lệ tấn công trong tập là 15,7%):

| Hệ thống | Precision tấn công | Recall tấn công | Normal bị báo động |
| --- | ---: | ---: | ---: |
| LR, 4 lớp | 0,250 | 0,209 | 11,7% |
| kNN-5, 4 lớp | 0,204 | 0,501 | 36,3% |

  LR bỏ lọt gần 80% tấn công. kNN bắt được một nửa, nhưng đổi lại báo động nhầm hơn 1/3 request bình thường.
- **Ma trận nhầm lẫn của LR (4 lớp):** 2.060/2.254 câu OS Command và 1.952/2.262 câu Path Traversal bị đoán là NORMAL. Ngược lại, 3.128 câu Normal bị đoán là OS Command. Riêng SQL Injection, loại có từ khóa đặc trưng (`OR '…'='`, `UNION SELECT`), là lớp tấn công duy nhất được nhận ra ở mức đáng kể.
- **Theo `inContext`:** bỏ các tấn công `inContext = FALSE` thì kết quả gần như không đổi (LR 0,318, kNN 0,334). Các tấn công `inContext = FALSE` cũng chỉ kém hơn chút ít.

## 5. Vì sao kém? (chẩn đoán)

1. **Không phải do MiniLM cắt 256 token.** Dựa vào `attackIntervall`, chỉ 345/6.531 câu tấn công (5,3%) có payload nằm sau cửa sổ 254 token. Ở các câu thấy được payload, recall vẫn thấp (LR 0,21; kNN 0,51).
2. **Lệch miền thật sự.** ECML/PKDD 2007 được tạo một phần nhân tạo và đã **ẩn danh hóa**: mọi đường dẫn, tên tham số và giá trị đều bị thay bằng chuỗi ngẫu nhiên (vd `/inssgtz7ieltdSstbw7e/neQhmsdwu7imdb0etet/...`), header cũng sinh ngẫu nhiên (User-Agent kiểu `lnujse/3.5.6.9`). Request Normal của ECML vì thế trông rất khác Normal của SR-BH (WordPress thật, trình duyệt thật). Embedding đặt chúng cạnh các ví dụ tấn công nhiều ký tự lạ, nên 36% Normal bị kNN báo động.
3. **Định nghĩa lớp khác nhau.** Nhãn PathTransversal của ECML gồm cả mẫu kiểu `collection(file:///c:/...)`. OsCommanding gồm cả `/scripts/..%255c../winnt/system32/cmd.exe?/c+dir`, vốn chứa luôn chuỗi duyệt thư mục. Taxonomy CAPEC của SR-BH không vạch ranh giới như vậy.
4. **Pool nhỏ, một miền:** chỉ 500 ví dụ mỗi lớp, tất cả lấy từ một hệ thống (SR-BH). Mô hình học "phong cách" của SR-BH nhiều hơn là bản chất payload.

## 6. Hạn chế

- Chỉ đánh giá được 4/6 lớp. Kết luận không nói gì về CODE_INJECTION và HTTP_RESPONSE_SPLITTING.
- URL, tham số và header của ECML bị che bằng chuỗi ngẫu nhiên theo đúng tài liệu bộ dữ liệu. Đây là một phần nguyên nhân lệch miền, nên con số ở đây có thể **bi quan hơn** so với khi chuyển sang lưu lượng thật của một hệ thống khác.
- Nguồn tải là bản sao trên GitHub, không phải trang gốc (trang gốc đang lỗi 500). Số mẫu khớp số công bố, nhưng không có checksum gốc để so.
- Dữ liệu ECML mất cân bằng mạnh (84% Normal). Macro-F1 nhạy với precision của các lớp nhỏ.
- Không tinh chỉnh gì trên ECML (đúng mục đích kiểm tra tổng quát). Thêm vài ví dụ ECML vào pool có thể cải thiện nhiều, nhưng khi đó không còn là đánh giá độc lập.

## 7. Ý nghĩa cho báo cáo

- Không thể dùng ECML/PKDD 2007 để nói "mô hình tổng quát tốt". Kết luận trung thực: **mô hình (cả LR lẫn kNN trên embedding MiniLM) hoạt động tốt trong miền SR-BH, nhưng giảm mạnh khi chuyển sang ECML/PKDD 2007**. Chỉ SQL Injection còn nhận ra được một phần.
- Khi trình bày, nên kèm hai mốc 0,23 (toàn NORMAL) và 0,25 (ngẫu nhiên) để người đọc thấy mức giảm.
- Nếu cần một bằng chứng tổng quát tích cực hơn, nên đối chiếu với thử nghiệm CSIC 2010 đang làm song song (dữ liệu không bị ẩn danh bằng chuỗi ngẫu nhiên), hoặc nêu rõ đây là hướng phát triển: thêm dữ liệu đa miền vào pool.
