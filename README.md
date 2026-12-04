# Label-Aware Retrieval cho phát hiện tấn công web bằng LLM

Đồ án môn Dự án CNTT (TDTU). Đề tài phân loại HTTP request thành 6 lớp (Normal và 5 loại tấn công) bằng LLM theo kiểu **In-Context Learning**: đưa cho model vài ví dụ có nhãn rồi hỏi nhãn của request mới. Câu hỏi chính: **chọn ví dụ có xét đến nhãn (label-aware) có tốt hơn chọn ví dụ chỉ theo độ giống nhau về nội dung không?**

LLM được dùng nguyên trạng qua API (**inference-only**), không huấn luyện hay fine-tune. Riêng mốc so sánh bổ sung có một bộ phân loại hồi quy logistic được huấn luyện trên embedding của 3.000 ví dụ trong pool.

**Bắt đầu đọc:** [Báo cáo cuối kỳ (PDF)](reports/final/TruongDinhTu_52300264_52300266_final.pdf) · [Hướng dẫn đọc và chạy code](reports/guides/huong_dan_doc_va_chay_code.md) · [Mục lục tài liệu](reports/README.md) · [Báo cáo giữa kỳ](reports/midterm/bao_cao_giua_ky.md)

**Sơ đồ hệ thống:** [Workflow, các pipeline và code flow](reports/guides/so_do_workflow_pipeline_code_flow.md) — sơ đồ Mermaid từ chuẩn bị dữ liệu đến retrieval, LLM, resume và phân tích kết quả. **Đọc hiểu code chi tiết:** [lần theo từng command đến từng hàm](reports/guides/huong_dan_doc_hieu_code.md).

## Các pipeline

Mọi pipeline dùng chung một LLM (Groq `openai/gpt-oss-20b`, temperature 0, `reasoning_effort` low), một khung prompt và cùng **k = 4** ví dụ (mỗi ví dụ cắt ở 500 ký tự). Chỉ khác **cách chọn ví dụ**.

| Pipeline | Cách chọn ví dụ | Vai trò |
| --- | --- | --- |
| **kNN vote** | Không gọi LLM: bỏ phiếu nhãn của 5 láng giềng gần nhất | Baseline không LLM; nguồn prior rẻ cho C |
| **A0** | Không có ví dụ (zero-shot) | Năng lực gốc của LLM; nguồn prior cho C |
| **A1** | 4 ví dụ cố định cho mọi request | Kiểm tra: có ví dụ là đủ, hay ví dụ phải liên quan? |
| **B** | Top-4 giống nhất theo embedding | Baseline retrieval chính |
| **BAL** | Từ top-30, lấy luân phiên theo lớp | Cân bằng nhãn có giúp không? |
| **C** | Từ top-30, xếp lại theo `similarity + 0,1·1[nhãn = prior]`, prior từ kNN hoặc A0 | Phương pháp label-aware đề xuất |
| C-oracle | Như C nhưng prior = nhãn thật | Chỉ để phân tích: mức trần nếu prior luôn đúng |
| C-gated | Như C khi nhãn prior chiếm từ 70% phiếu kNN, ngược lại chọn như B | Chỉ dùng prior khi đủ tự tin |

Các phương án bổ sung: sáu cách chọn ví dụ đã công bố ([vòng cải tiến](reports/experiments/cai_tien_pipeline_c.md)), B-cleanpool (bỏ ví dụ Normal nghi sai nhãn khỏi pool, [kết quả](reports/experiments/ket_qua_pool_sach.md)) và bộ phân loại hồi quy logistic ([kết quả](reports/experiments/ket_qua_baseline_co_huan_luyen.md)). Ngoài ra có một phép kiểm tra chuyển miền trên CSIC 2010 và ECML/PKDD 2007 khi chỉ dùng kho ví dụ SR-BH 2020 ([CSIC](reports/experiments/ket_qua_csic2010.md), [ECML](reports/experiments/ket_qua_ecml_pkdd.md), [các phương án LLM](reports/experiments/ket_qua_llm_chuyen_mien.md)).

```text
HTTP request ──► embedding ──► top-30 ứng viên từ pool (kèm nhãn)
     │                                   │
     └──► prior (kNN / A0) ──────────────┴──► chọn k = 4 ví dụ (B / BAL / C / C-gated)
                                                      │
                                     prompt (ví dụ + request) ──► LLM ──► nhãn
```

## Kết quả trên tập test 1–300 (50/lớp)

Cấu hình được khóa trước khi chạy test ([cau_hinh_khoa.md](reports/experiments/cau_hinh_khoa.md)). Bảng đầy đủ: [src/artifacts/reports/test/comparison.md](src/artifacts/reports/test/comparison.md).

| Pipeline | Macro-F1 (gpt-oss-20b) | Δ so với B, CI 95% | Macro-F1 (gpt-oss-120b) |
| --- | ---: | --- | ---: |
| kNN vote (không LLM) | 0,742 | — | — |
| A0 zero-shot | 0,834 | −0,047 [−0,081; −0,016] | 0,793 |
| A1 cố định | 0,797 | −0,084 [−0,118; −0,051] | — |
| **B top-4** | **0,881** | — | **0,869** |
| BAL | 0,865 | −0,016 [−0,041; +0,008] | 0,862 |
| C, prior kNN | 0,862 | −0,019 [−0,047; +0,008] | 0,866 |
| C, prior A0 | 0,861 | −0,020 [−0,042; −0,002] | 0,854 |
| C-oracle (phân tích) | 0,900 | +0,019 [−0,003; +0,043] | 0,880 |

## Kết quả trên các tập test (gpt-oss-20b)

Ba tập độc lập, mỗi tập 300 request. Cột cuối là chênh lệch Macro-F1 so với B trên phần gộp; số trong ngoặc là số request được gộp.

| Phương án | Test 1–300 | Test 301–600 | Test mới | Gộp: Δ so với B |
| --- | ---: | ---: | ---: | --- |
| kNN vote (không LLM) | 0,742 | 0,780 | 0,747 | — |
| A0 zero-shot | 0,834 | — | 0,763 | −0,058 (600), p < 0,001 |
| A1 cố định | 0,797 | — | 0,811 | −0,052 (600), p < 0,001 |
| **B top-4** | **0,881** | **0,869** | **0,833** | — |
| BAL | 0,865 | — | 0,833 | −0,008 (600), p = 0,46 |
| C, prior kNN | 0,862 | 0,873 | 0,854 | +0,002 (900), p = 1,00 |
| C, prior A0 | 0,861 | — | 0,840 | −0,006 (600), p = 0,50 |
| C-gated | — | 0,882 | 0,841 | +0,010 (600), p = 0,11 |
| C-oracle (phân tích) | 0,900 | — | 0,866 | **+0,026** (600), p = 0,004 |
| Hồi quy logistic (có huấn luyện) | 0,883 | 0,883 | 0,904 | +0,029 (900), p = 0,036 |

p là p-value của kiểm định McNemar. Số liệu: [`src/artifacts/reports/`](src/artifacts/reports/) (`test/`, `test_301_600/`, `test_fresh/`, `pooled/`, `supervised_baseline/`, `csic_2010_eval/`, `ecml_pkdd_eval/`) và [`src/artifacts/runs_external/`](src/artifacts/runs_external/) (LLM chuyển miền).

## Kết luận chính

1. Ví dụ phải **liên quan**: B hơn cả không ví dụ (A0) và ví dụ cố định (A1) có ý nghĩa thống kê trên phần gộp.
2. Label-aware rerank (C) **không** vượt B với prior thực tế. Trên test 1–300, khi prior kNN sai, C làm hỏng 11 câu và chỉ sửa 2.
3. Với prior luôn đúng (C-oracle), C **hơn B có ý nghĩa thống kê** trên 600 request gộp (+0,026, p = 0,004); riêng test 1–300 thì chưa. Nút thắt là **chất lượng prior**, không phải cách rerank.
4. Các cải tiến (C-gated, sáu phương pháp đã công bố, B-cleanpool) chưa phương án nào vượt B có ý nghĩa thống kê. Chạy lại cùng một cấu hình làm Macro-F1 dao động khoảng 0,01.
5. Bộ phân loại hồi quy logistic trên cùng 3.000 ví dụ **không kém B**: ngang ở hai tập và cao hơn ở tập test mới. Đề tài không kết luận rằng LLM tốt hơn hướng có huấn luyện.
6. Nhãn Normal của bộ dữ liệu có nhiễu: hai thành viên rà độc lập 36 request đáng ngờ, cùng xác nhận 32 request có mã tấn công ([kết quả rà soát](reports/experiments/ra_soat/ket_qua_ra_soat_36.md)).
7. Trên test 1–300, đổi sang model lớn hơn gpt-oss-120b không làm đổi kết luận ([thí nghiệm bổ sung](reports/experiments/thi_nghiem_bo_sung_120b.md)).
8. Chuyển miền (300 request mỗi bộ): hồi quy logistic và kNN học trên SR-BH 2020 chuyển sang bộ khác kém; LLM không ví dụ (A0) đạt Macro-F1 0,766 trên ECML/PKDD 2007 so với 0,228 của hồi quy logistic, nhưng không hơn kNN trên CSIC 2010. Ví dụ lấy từ SR-BH (B, C) không giúp thêm trên cả hai bộ.

Chi phí API cho toàn bộ thực nghiệm trên (hơn 14.000 lượt gọi) khoảng 1,9 USD theo giá tham khảo. Sổ chi phí tính theo giá gấp đôi nên ghi cao hơn: [`api_spend_ledger.json`](src/artifacts/api_spend_ledger.json) (20b), [`api_spend_ledger_120b.json`](src/artifacts/api_spend_ledger_120b.json) (120b).

## Cấu trúc repo

```text
.
├── README.md
├── readme.txt                    # hướng dẫn cài và chạy dạng văn bản thuần (kèm bài nộp)
├── requirements.txt              # thư viện cho code thí nghiệm
├── requirements-demo.txt         # thêm Streamlit cho app demo
├── env.example                   # mẫu file .env (key để trống)
├── .streamlit/                   # cấu hình app demo (chỉ mở trên localhost)
├── src/
│   ├── preprocessing/            # (1) CSV gốc SR-BH 2020 → pool / validation / test; khảo sát CSIC 2010
│   ├── retrieval/                # (2) embedding, index, kNN, các cách chọn ví dụ
│   ├── experiments/              # (3) build_retrieval, eval_retrieval, run_llm, run_suite.sh, analyze_gating
│   ├── llm/                      #     client gọi API (Groq, tương thích OpenAI) + parser nhãn
│   ├── analysis/                 # (4) metric, bootstrap, McNemar, gộp tập, nhãn nhiễu, hồi quy logistic, chuyển miền
│   ├── demo/                     #     app demo Streamlit: B và C, bật thêm A0 và C-gated
│   ├── common/                   #     khóa thư mục chạy được trên Windows/Linux, chốt ngân sách
│   ├── configs/                  #     data.json, llm/, experiments/ (20b), experiments_120b/
│   ├── tests/                    #     103 bài kiểm thử tự động (không gọi API)
│   ├── notebooks/                #     notebook khảo sát dữ liệu
│   ├── data/                     #     dataset gốc và đã xử lý (không có trên Git vì file > 100MB; có trong bài nộp)
│   └── artifacts/
│       ├── data/                 #     thống kê, audit rò rỉ, kiểm chứng tái lập
│       ├── retrieval/minilm/     #     neighbors và đánh giá retrieval/kNN
│       ├── runs/                 #     dự đoán: validation, test, test_301_600, test_fresh và các lần chạy lại
│       ├── runs_120b/            #     dự đoán với gpt-oss-120b (test)
│       ├── runs_external/        #     LLM trên CSIC 2010 và ECML/PKDD 2007 (code, mẫu, dự đoán)
│       └── reports/              #     bảng so sánh, gộp tập, gating, nhãn nhiễu, hồi quy logistic
├── reports/                      # tài liệu, báo cáo — xem reports/README.md
└── workspace/                    # ghi chép làm việc của hai thành viên
```

## Chạy lại

Mọi lệnh chạy từ thư mục gốc repo, Python ≥ 3.10 (đã kiểm chứng 3.11.9 trên Windows 11). Hướng dẫn chi tiết cho cả PowerShell và Git Bash: [huong_dan_chay_thuc_nghiem.md](reports/guides/huong_dan_chay_thuc_nghiem.md).

```bash
python -m venv .venv
source .venv/Scripts/activate      # Git Bash trên Windows; Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s src/tests
```

Các bước (bước 1–3 và 5 không cần API key):

```bash
# 1. Dữ liệu: đặt CSV SR-BH 2020 vào src/data/raw/ (xem reports/dataset/huong_dan_xu_ly_du_lieu.md)
python -m src.preprocessing.prepare --config src/configs/data.json
# 2. Embedding pool và tìm top-30 ứng viên
python -m src.experiments.build_retrieval --output src/artifacts/retrieval/minilm
python -m src.experiments.build_retrieval --output src/artifacts/retrieval/minilm --add-split test
# 3. Đánh giá retrieval và kNN
python -m src.experiments.eval_retrieval --retrieval src/artifacts/retrieval/minilm --split validation
# 4. Các pipeline LLM (cần key trong .env, tạo từ env.example)
bash src/experiments/run_suite.sh validation
EXTRA=1 bash src/experiments/run_suite.sh validation
# 5. So sánh
# (ghi ra thư mục mới: runs/validation có cả run của vòng cải tiến, ghi vào reports/validation sẽ đè bảng gốc)
python -m src.analysis.compare --split validation --runs "src/artifacts/runs/validation/*" --output src/artifacts/reports_thu/validation
```

Muốn thử luồng mà không tốn API, dùng LLM giả: `--llm src/configs/llm/mock.json` với `run_llm` (xem hướng dẫn).

**An toàn khi chạy:**

- Chỉ dùng **một** key Groq trong `.env`; điều khoản của Groq không cho dùng nhiều tài khoản để vượt giới hạn.
- Chốt ngân sách (`src/configs/llm/budget.json`) dừng **trước khi** chi phí ước tính vượt 4,5 USD.
- Tập test bị khóa: phải có `--locked` (script) hoặc `--allow-test` (run_llm).
- Run đã xong thì được bỏ qua; run dở chạy tiếp từ chỗ dừng.

## Demo

App nhỏ chạy trên máy (Streamlit, [`src/demo/app.py`](src/demo/app.py)): dán một HTTP request hoặc chọn 1 trong 8 ví dụ lấy từ tập validation, app hiện song song B và C (prior kNN, λ = 0,1): hàng kết quả so với nhãn của dataset, URI đã giải mã, prior kNN và phiếu của 5 láng giềng, 4 ví dụ được chọn (nhãn, similarity, điểm). Có công tắc bật thêm A0 (zero-shot) và C-gated. App dùng lại đúng code và cấu hình đã khóa của thực nghiệm.

```bash
pip install -r requirements-demo.txt
streamlit run src/demo/app.py
```

Mở trình duyệt ở `http://localhost:8501`. Lần đầu mất khoảng 1 phút để nạp model embedding.
- Mặc định là **Phát lại**: không gọi API, không cần key; hiện câu trả lời LLM đã ghi trong run validation cho 8 ví dụ có sẵn (chỉ khi 4 ví dụ chọn lúc demo trùng lúc ghi). Request tự nhập không có câu trả lời.
- **Mock**: không gọi API; nhãn "LLM" chỉ là nhãn đa số của 4 ví dụ, không phải kết quả của LLM.
- Chọn **Groq thật** ở thanh bên: key đọc từ `.env` (giống `--env-file`), mỗi lần gọi đều qua chốt ngân sách `budget.json` và ghi vào cùng sổ chi phí. Câu trả lời được nhớ lại, nên bấm lại cùng request không tốn thêm. Mỗi request tốn khoảng 2–4 lần gọi (B, C, A0, C-gated; prompt trùng nhau chỉ gọi một lần), dưới 0,001 USD.
- Nếu thiếu `src/artifacts/retrieval/minilm/pool_vectors.npy` (không có trên Git), app tự mã hóa lại pool lần đầu (vài phút) mà không đụng đến file neighbors. App cần dữ liệu đã xử lý trong `src/data/processed/sr_bh_v1/` (bước 1 ở trên).
- `.streamlit/config.toml` chỉ mở app trên `localhost`, để người khác trong cùng mạng không dùng được key.

## Dữ liệu

[SR-BH 2020](reports/dataset/khao_sat_sr_bh_2020.md) (Harvard Dataverse, CC0): 907.815 bản ghi gốc. Chỉ giữ request có đúng một nhãn, còn 466.267 request không trùng. Chia theo nhóm 70/15/15 (seed 42) để tránh rò rỉ giữa các tập.

6 lớp: `NORMAL`, `SQL_INJECTION`, `PATH_TRAVERSAL`, `CODE_INJECTION`, `HTTP_RESPONSE_SPLITTING`, `OS_COMMAND_INJECTION`.

Dùng: pool 3.000 (500/lớp), validation 200, test 600 (chia hai nửa 300) và một tập test mới 300 (`test_fresh`), mỗi tập 300 có 50 request mỗi lớp. Lý do chọn dataset và giới hạn (nhiễu nhãn ở lớp Normal): [quyet_dinh_dataset.md](reports/dataset/quyet_dinh_dataset.md).
