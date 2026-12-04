TRUY XUẤT NHẬN BIẾT NHÃN PHỤC VỤ PHÁT HIỆN TẤN CÔNG WEB DỰA TRÊN MÔ HÌNH NGÔN NGỮ LỚN
(Label-Aware Retrieval cho phát hiện tấn công web bằng LLM)

Dự án Công nghệ thông tin - Khoa Công nghệ thông tin, Trường Đại học Tôn Đức Thắng, 2026
Sinh viên: Phạm Thủy Tiên - 52300264
           Lê Nguyễn Cát Tường - 52300266
Người hướng dẫn: TS. Trương Đình Tú
GitHub: https://github.com/tuonglnc/label-aware-web-detection


1. GIỚI THIỆU
-------------
Đề tài phân loại HTTP request thành 6 lớp (NORMAL, SQL_INJECTION, PATH_TRAVERSAL,
CODE_INJECTION, HTTP_RESPONSE_SPLITTING, OS_COMMAND_INJECTION) bằng LLM theo kiểu
In-Context Learning: đưa cho LLM vài ví dụ có nhãn rồi hỏi nhãn của request mới.
Câu hỏi chính: chọn ví dụ có xét đến nhãn (label-aware) có tốt hơn chọn ví dụ chỉ
theo độ giống nhau về nội dung không.

LLM được gọi qua API của Groq (model openai/gpt-oss-20b), không huấn luyện hay
fine-tune. Mô tả đầy đủ, kết quả và kết luận: README.md và báo cáo trong reports/final/.


2. CẤU TRÚC THƯ MỤC
-------------------
Trong bài nộp, mã nguồn nằm trong thư mục Source\. Mọi lệnh bên dưới chạy từ thư mục này.

  readme.txt                  file này
  README.md                   tổng quan, kết quả chính (xem đẹp hơn trên GitHub)
  requirements.txt            thư viện Python cho code thí nghiệm
  requirements-demo.txt       thêm Streamlit cho app demo
  env.example                 mẫu file .env để điền API key Groq
  src\preprocessing\          (1) xử lý dataset gốc thành pool / validation / test
  src\retrieval\              (2) embedding, tìm láng giềng, các cách chọn ví dụ
  src\experiments\            (3) chạy các pipeline LLM
  src\llm\                    client gọi API Groq
  src\analysis\               (4) tính metric, kiểm định thống kê, so sánh
  src\demo\                   app demo Streamlit
  src\configs\                cấu hình dữ liệu, LLM và từng thí nghiệm
  src\tests\                  103 bài kiểm thử tự động (không gọi API)
  src\data\raw\               DATASET GỐC (xem mục 3)
  src\data\processed\         dataset đã xử lý, dùng được ngay
  src\artifacts\              kết quả đã chạy: dự đoán của LLM, bảng so sánh, sổ chi phí API
  reports\                    báo cáo cuối kỳ, giữa kỳ, hướng dẫn, tài liệu thực nghiệm


3. DATASET
----------
Bài nộp đã kèm sẵn dataset trong src\data\. Trên GitHub không có thư mục này vì có
file lớn hơn 100MB (giới hạn của GitHub).

a) SR-BH 2020 (dataset chính)
   File: src\data\raw\data_capec_multilabel.csv (417MB, 907.815 bản ghi)
   Nguồn: Harvard Dataverse, DOI 10.7910/DVN/OGOIXX, giấy phép CC0
   Link tải: https://dataverse.harvard.edu/api/access/datafile/6319496

b) CSIC 2010 (chỉ dùng để kiểm tra chuyển miền)
   File: src\data\raw\csic_2010\ (3 file .txt)
   Link tải: xem src\configs\csic_2010_sources.json

c) ECML/PKDD 2007 (chỉ dùng để kiểm tra chuyển miền)
   File: src\data\raw\ecml_pkdd_2007\learning_dataset.xml
   Link tải: xem reports\experiments\ket_qua_ecml_pkdd.md

Dữ liệu đã xử lý trong src\data\processed\:
   sr_bh_v1\            pool 3.000 ví dụ, validation, test, test mới (test_fresh)
   csic_2010_vectors\   embedding của CSIC 2010
   ecml_pkdd_2007\      request và embedding của ECML/PKDD 2007

Có dữ liệu đã xử lý thì KHÔNG cần chạy lại bước xử lý (mục 5, bước 1).


4. CÀI ĐẶT
----------
Yêu cầu: Python 3.10 trở lên (đã kiểm chứng Python 3.11.9 trên Windows 11, chạy bằng
CPU, không cần GPU). Lần chạy đầu cần Internet để cài thư viện và tải model embedding
all-MiniLM-L6-v2 (khoảng 90MB, tự tải).

Mở PowerShell tại thư mục Source rồi chạy:

  python -m venv .venv
  .venv\Scripts\Activate.ps1
  pip install -r requirements-demo.txt

(Nếu PowerShell chặn Activate.ps1, chạy trước:
  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass)

Kiểm tra cài đặt bằng bộ test tự động (không gọi API, khoảng 1 phút):

  python -m unittest discover -s src/tests


5. CHẠY DỰ ÁN
-------------
a) App demo (cách nhanh nhất để xem kết quả)

  streamlit run src/demo/app.py

  Mở trình duyệt ở http://localhost:8501. Lần đầu mất khoảng 1 phút để nạp model.
  Chọn 1 trong 8 ví dụ có sẵn hoặc dán một HTTP request; app hiện song song cách
  chọn ví dụ B (giống nhất) và C (label-aware), các ví dụ được chọn và nhãn dự đoán.
  - Chế độ mặc định "Phát lại": không gọi API, không cần key.
  - Chế độ "Groq thật": cần API key (xem mục c).

b) Chạy lại các bước thực nghiệm không cần API key

  # Bước 1 (có thể bỏ qua vì đã có dữ liệu đã xử lý): xử lý dataset gốc
  python -m src.preprocessing.prepare --config src/configs/data.json

  # Bước 2: đánh giá retrieval và kNN trên tập validation
  python -m src.experiments.eval_retrieval --retrieval src/artifacts/retrieval/minilm --split validation --output src/artifacts/reports_thu/retrieval_validation

  # Bước 3: tính lại bảng so sánh tập test 1-300 từ dự đoán LLM đã lưu
  #         (Macro-F1, khoảng tin cậy, McNemar; khoảng 1 phút)
  python -m src.analysis.compare --split test --runs "src/artifacts/runs/test/*" --output src/artifacts/reports_thu/test

  Kết quả ghi vào src\artifacts\reports_thu\ để không đè lên kết quả gốc. Mở file
  src\artifacts\reports_thu\test\comparison.md: số liệu trùng với bảng gốc trong
  src\artifacts\reports\test\comparison.md và bảng kết quả tập test trong báo cáo.
  Kết quả gốc của các tập khác nằm trong src\artifacts\reports\ (test_301_600\,
  test_fresh\, pooled\, ...).

c) Chạy một pipeline LLM

  Thử luồng chạy bằng LLM giả (không gọi API, không cần key), 10 request đầu:

  python -m src.experiments.run_llm --config src/configs/experiments/B_k4.json --llm src/configs/llm/mock.json --split validation --limit 10 --output src/artifacts/runs_mock/B_k4

  Gọi LLM thật (tốn phí API, cần key Groq riêng):

  Copy-Item env.example .env
  (mở .env, điền key Groq vào dòng A0_API_KEY)

  python -m src.experiments.run_llm --config src/configs/experiments/B_k4.json --llm src/configs/llm/groq.json --env-file .env --budget src/configs/llm/budget.json --split validation --limit 10 --output src/artifacts/runs_thu/B_k4

  Ghi chú:
  - Mỗi lần chạy cần một thư mục --output mới; chạy lại cùng thư mục thì phần đã xong
    được bỏ qua, phần dở chạy tiếp.
  - --budget dừng trước khi chi phí ước tính vượt 4,5 USD.
  - Tập test bị khóa, phải thêm --allow-test mới chạy được.
  - Các file cấu hình pipeline khác (A0, A1, BAL, C_knn, C_gated, ...) nằm trong
    src\configs\experiments\.


6. TÀI LIỆU THAM KHẢO TRONG DỰ ÁN
---------------------------------
  reports\final\                                  báo cáo cuối kỳ (Word, PDF)
  reports\guides\huong_dan_doc_va_chay_code.md    giải thích từng file code
  reports\guides\huong_dan_chay_thuc_nghiem.md    toàn bộ lệnh chạy từng bước
  reports\README.md                               mục lục tài liệu
