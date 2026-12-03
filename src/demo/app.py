"""Demo Streamlit: so sánh Pipeline B (top-4) và C (label-aware, prior kNN, λ = 0,1) cho một HTTP request,
bật thêm được A0 (không ví dụ) và C-gated.

Chạy từ thư mục gốc repo (cần `pip install -r requirements-demo.txt`):

    streamlit run src/demo/app.py

- Chế độ **phát lại** (mặc định): không gọi API; hiện câu trả lời LLM thật đã ghi trong run validation
  cho các ví dụ có sẵn. Request tự nhập không có câu trả lời đã ghi.
- Chế độ **mock**: không gọi API, không cần key. Nhãn "LLM" chỉ là nhãn đa số của 4 ví dụ
  (DemoMajorityMock), KHÔNG phải năng lực của LLM.
- Chế độ **Groq thật**: đọc A0_API_KEY từ file `.env` (cơ chế `load_env_file` của run_llm), mọi lần
  gọi đều qua chốt ngân sách `src/configs/llm/budget.json`, câu trả lời được cache theo prompt.

Phần xử lý nằm trong `src/demo/core.py`; file này chỉ vẽ giao diện.
"""

import json
from pathlib import Path
import sys
from urllib.parse import unquote_plus

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # `streamlit run` chỉ thêm thư mục src/demo vào sys.path
    sys.path.insert(0, str(ROOT))

from src.common.budget import SpendLedger  # noqa: E402
from src.demo.core import (BUDGET_CONFIG, DemoEngine, build_request_text, load_examples,  # noqa: E402
                           load_recorded, load_retrieval, parse_raw_http, request_fields)
from src.experiments.run_llm import load_env_file, load_llm  # noqa: E402
from src.retrieval.embedding import SentenceTransformerEncoder, encode_requests  # noqa: E402

RETRIEVAL_DIR = ROOT / "src/artifacts/retrieval/minilm"
LLM_CONFIGS = {"mock": ROOT / "src/configs/llm/mock.json", "groq": ROOT / "src/configs/llm/groq.json"}
CUSTOM = "(Tự nhập request)"
RECORDED_LLM = {"backend": "recorded", "model": "openai/gpt-oss-20b", "max_request_chars": 32768}
MODES = {"recorded": "Phát lại câu trả lời đã ghi (không cần mạng)",
         "groq": "Groq thật: openai/gpt-oss-20b",
         "mock": "Mock (LLM giả, chỉ để thử luồng)"}
STATUS_TEXT = {"ok": "", "invalid_output": "LLM trả lời sai định dạng", "backend_error": "lỗi API",
               "budget_exhausted": "dừng vì chốt ngân sách", "not_recorded": "chưa ghi, hãy chọn Groq thật",
               "recorded_mismatch": "ví dụ khác lúc ghi"}


@st.cache_resource(show_spinner="Đang nạp model embedding và kho 3.000 ví dụ (lần đầu ~1 phút)…")
def get_retrieval():
    manifest = json.loads((RETRIEVAL_DIR / "manifest.json").read_text(encoding="utf-8"))["encoder"]
    encoder = SentenceTransformerEncoder(manifest["model"], manifest["max_seq_length"])
    pool, index = load_retrieval(encoder, RETRIEVAL_DIR)
    encode_requests(encoder, [{"request_text": "warm up"}])  # nạp model ngay, lần bấm đầu không phải chờ
    return encoder, pool, index


@st.cache_resource(show_spinner=False)
def get_engine(mode, env_file):
    """Một engine (kèm cache câu trả lời) cho mỗi chế độ; giữ suốt thời gian server chạy."""
    encoder, pool, index = get_retrieval()
    if mode == "recorded":
        return DemoEngine(encoder, pool, index, RECORDED_LLM, recorded=load_recorded())
    if mode == "groq":
        load_env_file(ROOT / env_file)
    budget = lambda: SpendLedger.from_config(BUDGET_CONFIG, ROOT)
    return DemoEngine(encoder, pool, index, load_llm(LLM_CONFIGS[mode]), budget=budget)


def fill_from_example():
    """Chọn ví dụ có sẵn → điền vào form."""
    choice = st.session_state.example
    if choice == CUSTOM:
        return
    example = next(e for e in load_examples() if e["title"] == choice)
    for field, value in request_fields(example["request_text"]).items():
        st.session_state[field] = value
    st.session_state.raw = ""
    st.session_state.result = None


def mark_custom():
    """Người dùng sửa form → request không còn là ví dụ có sẵn (không hiện nhãn thật nữa)."""
    st.session_state.example = CUSTOM


def show_verdict(column, title, answer, true_label, mode):
    """Một ô kết quả: xanh nếu khớp nhãn của dataset, đỏ nếu không; mock và request tự nhập thì không chấm."""
    column.markdown(f"**{title}**")
    if answer["status"] != "ok":
        column.warning(STATUS_TEXT.get(answer["status"], answer["status"]))
        return
    label = f"`{answer['label']}`"
    if mode == "mock" or not true_label:
        column.info(label)
    elif answer["label"] == true_label:
        column.success(f"✓ {label}")
    else:
        column.error(f"✗ {label}")
    if mode == "recorded":
        column.caption("đã ghi từ run validation")
    elif mode == "groq":
        note = "lấy từ cache" if answer["cached"] else "vừa gọi LLM"
        if answer.get("usage"):
            note += f" · {answer['usage'].get('total_tokens', '?')} token"
        column.caption(note)


def show_demos(column, title, answer, other_ids, other_name):
    column.markdown(f"**{title}**")
    rows = [{"nhãn": d["label"] + (" ✱" if d["request_id"] not in other_ids else ""),
             "sim": round(d["similarity"], 4), "điểm": round(d["score"], 4), "rank": d["rank"]}
            for d in answer["demos"]]
    column.dataframe(rows, hide_index=True, width="stretch")
    column.caption(f"✱ = ví dụ {other_name} không chọn")
    with column.expander("Xem nội dung 4 ví dụ và prompt gửi LLM"):
        for i, d in enumerate(answer["demos"]):
            st.markdown(f"**Ví dụ {i + 1}** · `{d['label']}` · `{d['request_id'][:12]}`")
            st.code(json.loads(d["request_text"]).get("uri", ""), language=None, wrap_lines=True)
        st.markdown("**Prompt (phần user)**")
        st.code(answer["messages"][-1]["content"], language="json", wrap_lines=True)


def current_fields():
    """Các trường của request đang nằm trên form (ô HTTP thô được ưu tiên)."""
    if (st.session_state.get("raw") or "").strip():
        return parse_raw_http(st.session_state.raw)
    fields = {k: st.session_state.get(k) or "" for k in ("method", "uri", "headers", "body")}
    fields["protocol"] = st.session_state.get("protocol") or "HTTP/1.1"
    return fields


def decoded(text):
    """Giải mã URL để người xem đọc được; ký tự xuống dòng được viết thành \\r \\n cho thấy rõ."""
    return unquote_plus(text).replace("\r", "\\r").replace("\n", "\\n")


def budget_caption():
    ledger = SpendLedger.from_config(BUDGET_CONFIG, ROOT)
    return f"Sổ chi phí: ~{ledger.spent_usd:.4f} / {ledger.limit_usd:.2f} USD (ước tính giá cố ý đặt cao)"


def main():
    st.set_page_config(page_title="Label-aware demo", layout="wide")
    st.markdown("### Phát hiện tấn công web bằng LLM: chọn ví dụ theo B và C")
    st.caption("Phân loại một HTTP request vào 6 lớp của SR-BH 2020. B lấy 4 ví dụ giống nhất; "
               "C xếp lại top-30 theo similarity + 0,1·1[nhãn = prior], với prior = kNN vote của 5 láng giềng.")
    st.session_state.setdefault("result", None)

    with st.sidebar:
        st.header("Cấu hình")
        mode = st.radio("LLM", list(MODES), format_func=MODES.get)
        env_file = ".env"
        if mode == "groq":
            env_file = st.text_input("File chứa key", ".env", help="Cần A0_API_KEY; key không bao giờ hiện ra.")
            st.caption(budget_caption())
        elif mode == "mock":
            st.info("Ở chế độ mock, nhãn 'LLM' = nhãn xuất hiện nhiều nhất trong 4 ví dụ. "
                    "Đây KHÔNG phải kết quả của LLM.")
        else:
            st.info("Hiện câu trả lời thật của gpt-oss-20b đã ghi khi chạy tập validation. "
                    "Chỉ có cho các ví dụ có sẵn.")
        with_a0 = st.toggle("Hiện thêm A0 (không có ví dụ)", value=False)
        with_gated = st.toggle("Hiện thêm C-gated", value=False,
                               help="Chỉ cộng điểm như C khi nhãn prior chiếm từ 70% phiếu kNN; ngược lại chọn như B.")
        st.caption("Đổi công tắc xong hãy bấm Phân loại lại.")
        st.divider()
        st.caption("Cấu hình đã khóa: k = 4, top-30 ứng viên, λ = 0,1, prior kNN k = 5, "
                   "ví dụ cắt ở 500 ký tự. Encoder all-MiniLM-L6-v2, pool 3.000 request.")

    get_retrieval()  # nạp ngay khi mở app, không đợi đến lần bấm đầu
    examples = load_examples()
    pick, button = st.columns([5, 1], vertical_alignment="bottom")
    pick.selectbox("Ví dụ có sẵn (lấy từ tập validation)", [CUSTOM] + [e["title"] for e in examples],
                   key="example", on_change=fill_from_example)
    clicked = button.button("Phân loại", type="primary", width="stretch")
    example = next((e for e in examples if e["title"] == st.session_state.example), None)
    if example:
        st.markdown(f"**Cần nhìn:** {example['hint']}")
    summary = st.empty()  # URI đã giải mã, điền sau khi form được vẽ

    with st.expander("Xem / sửa request", expanded=example is None):
        form_tab, raw_tab = st.tabs(["Điền từng trường", "Dán HTTP thô"])
        with form_tab:
            left, right = st.columns([1, 5])
            left.text_input("Method", key="method", placeholder="GET", on_change=mark_custom)
            right.text_input("URI", key="uri", placeholder="/blog/index.php?id=1", on_change=mark_custom)
            st.text_area("Headers (mỗi dòng `Tên: giá trị`)", key="headers", height=120,
                         placeholder="Host: test-site.com\nUser-Agent: Mozilla/5.0", on_change=mark_custom)
            st.text_area("Body", key="body", height=68, on_change=mark_custom)
        with raw_tab:
            st.text_area("Request HTTP thô (nếu điền ô này thì bỏ qua tab bên cạnh)", key="raw", height=200,
                         placeholder="GET /blog/index.php?id=1 HTTP/1.1\nHost: test-site.com\n\n",
                         on_change=mark_custom)

    try:
        uri = current_fields()["uri"]
    except ValueError:
        uri = ""
    if uri:
        with summary.container():
            st.caption("URI sau khi giải mã (chỉ để người xem đọc; mô hình nhận nguyên bản)")
            st.code(decoded(uri), language=None, wrap_lines=True)

    if clicked:
        try:
            fields = current_fields()
            if not fields["uri"]:
                raise ValueError("hãy nhập URI")
            request_text = build_request_text(**fields)
            # Chỉ coi là ví dụ có sẵn (có nhãn thật, có câu trả lời đã ghi) khi nội dung trùng nguyên văn.
            known = next((e for e in examples if e["request_text"] == request_text), None)
            with st.spinner("Đang tìm ví dụ và hỏi LLM…"):
                engine = get_engine(mode, env_file)
                data = engine.analyze(request_text, with_a0, with_gated,
                                      request_id=known["request_id"] if known else None)
            st.session_state.result = {"mode": mode, "true_label": known["label"] if known else None, "data": data}
        except (ValueError, OSError, KeyError) as exc:
            # Không in chi tiết lỗi của provider hay biến môi trường.
            st.error(f"Không chạy được: {type(exc).__name__}: {str(exc)[:200]}")
            st.session_state.result = None

    result = st.session_state.result
    if not result:
        return
    data, true_label, mode = result["data"], result["true_label"], result["mode"]
    if mode == "mock":
        st.warning("Kết quả từ LLM giả (mock), không chấm đúng sai.")

    systems = [(key, title) for key, title in (("A0", "A0: không ví dụ"), ("B", "B: giống nhất"),
                                               ("C", "C-kNN: ưu tiên nhãn"), ("C_gated", "C-gated")) if key in data]
    columns = st.columns(len(systems) + 1)
    columns[0].markdown("**Nhãn thật (dataset)**")
    columns[0].info(f"`{true_label}`" if true_label else "không có (tự nhập)")
    for column, (key, title) in zip(columns[1:], systems):
        show_verdict(column, title, data[key], true_label, mode)

    share = data["prior_share"]
    st.markdown(f"##### 1. Prior kNN: `{data['prior']}` ({share:.0%} phiếu)" if share is not None
                else f"##### 1. Prior kNN: `{data['prior']}`")
    left, right = st.columns([3, 2])
    left.dataframe([{"láng giềng": i + 1, "nhãn": c["label"], "similarity": round(c["similarity"], 4)}
                    for i, c in enumerate(data["neighbors"])], hide_index=True, width="stretch")
    right.dataframe([{"nhãn": label, "tổng phiếu": round(score, 4)}
                     for label, score in sorted(data["prior_votes"].items(), key=lambda kv: -kv[1])],
                    hide_index=True, width="stretch")
    right.caption("Mỗi láng giềng bỏ phiếu bằng độ giống của nó. B không dùng prior; C cộng 0,1 cho "
                  "ứng viên có nhãn trùng prior.")

    st.markdown("##### 2. Bốn ví dụ mỗi cách chọn")
    ids = {key: {d["request_id"] for d in data[key]["demos"]} for key in ("B", "C", "C_gated") if key in data}
    columns = st.columns(len(ids))
    show_demos(columns[0], "B", data["B"], ids["C"], "C-kNN")
    show_demos(columns[1], "C-kNN", data["C"], ids["B"], "B")
    if "C_gated" in ids:
        threshold = f"{data['gated_min_share']:.0%}"
        reason = (f"đủ tin (từ {threshold}), chọn như C" if data["gated_in"]
                  else f"chưa đủ tin (dưới {threshold}), chọn như B")
        show_demos(columns[2], f"C-gated: {reason}", data["C_gated"], ids["B"], "B")
    st.caption("sim = độ giống với request · điểm = điểm dùng để xếp hạng · rank = thứ hạng theo sim trong top-30")
    if ids["B"] == ids["C"]:
        st.info("B và C chọn cùng 4 ví dụ, nên prompt giống hệt nhau.")
    if mode == "groq":
        st.caption(budget_caption())


main()
