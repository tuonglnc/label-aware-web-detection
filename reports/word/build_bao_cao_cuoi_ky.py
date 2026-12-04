"""Dựng báo cáo CUỐI KỲ trên nền bản Word giữa kỳ (bản nhóm đã chỉnh tay).

    python reports/word/build_bao_cao_cuoi_ky.py
    python reports/word/export_word.py reports/word/out/Bao_cao_cuoi_ky_script.docx   # cập nhật mục lục + PDF

File dựng ra nằm trong reports/word/out/ (không commit), chưa có các phần chỉnh tay.
Bản nộp là reports/final/TruongDinhTu_52300264_52300266.docx; script không ghi vào đó.

Giữ nguyên bìa, lời cảm ơn, cam đoan, Chương 1–2 của bản giữa kỳ. Thay tóm tắt/abstract,
bổ sung Chương 3 (công trình liên quan, C-gated), viết mới Chương 4 (toàn bộ thực nghiệm),
Chương 5 (kết luận) và danh mục tài liệu tham khảo. Mọi con số lấy từ src/artifacts/.
"""
import copy
import os
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from report_lib import Report, set_text

ROOT = Path(__file__).resolve().parents[2]
WORD = ROOT / "reports/word"
# Bản nền: bản Word của Katun (Chương 1–3 mới, ngày 26/11/2026). Script giữ nguyên Chương 1–3 và dựng lại từ Chương 4.
BASE = WORD / "tpl" / "ban_nen_katun.docx"
# Bản báo cáo đúng format không có các ô "Nói ngắn gọn" / "Điều rút ra". Đặt KEEP_BOXES=1 để dựng
# bản giữ các ô này, lưu ở reports/word/out/TEMP/ (chỉ để tham khảo, không nộp).
KEEP_BOXES = os.environ.get("KEEP_BOXES") == "1"
OUT = WORD / "out" / ("TEMP" if KEEP_BOXES else "") / "Bao_cao_cuoi_ky_script.docx"
FIG = WORD / "figures"
ART = ROOT / "src/artifacts"


class FinalReport(Report):
    """Chú thích theo đúng kiểu của bản Word nhóm ("Hình 4.1. ...") và thêm ô "Nói ngắn gọn"."""

    def caption(self, kind, key, text, keep=False):
        self.count[kind] += 1
        self.refs[key] = f"{kind} {self.chapter}.{self.count[kind]}"
        par = self.doc.add_paragraph(style="Caption")
        par.paragraph_format.keep_with_next = keep
        par.add_run(f"{kind} ")
        self._field(par, " STYLEREF 1 \\s ", str(self.chapter))
        par.add_run(".")
        self._field(par, f" SEQ {kind} \\* ARABIC \\s 1 ", str(self.count[kind]))
        par.add_run(": " + text)
        return par

    def box(self, text, title="Nói ngắn gọn"):
        """Ô nền nhạt tóm tắt ý chính cho người đọc không chuyên (bỏ qua khi KEEP_BOXES không bật)."""
        if not KEEP_BOXES:
            return
        table = self.doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        self._borders(table, color="9DC3E6")
        table.autofit = False
        tblpr = table._tbl.tblPr
        for tag, attrs in (("w:tblW", {"w:w": "8788", "w:type": "dxa"}), ("w:tblLayout", {"w:type": "fixed"})):
            el = tblpr.find(qn(tag))
            if el is None:
                el = OxmlElement(tag); tblpr.append(el)
            for k, v in attrs.items():
                el.set(qn(k), v)
        for col in table._tbl.tblGrid.findall(qn("w:gridCol")):
            col.set(qn("w:w"), "8788")
        cell = table.cell(0, 0)
        cell.width = Cm(15.5)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "EAF2FA")
        cell._tc.get_or_add_tcPr().append(shd)
        par = cell.paragraphs[0]
        par.style = self.doc.styles["Normal"]
        fmt = par.paragraph_format
        fmt.space_before = Pt(4); fmt.space_after = Pt(4); fmt.line_spacing = 1.15
        self.runs(par, f"[b]{title}:[/b] {text}", size=12)
        self.gap()

    def page_break(self):
        par = self.doc.add_paragraph(style="Nội dung văn bản")
        run = par.add_run()
        br = OxmlElement("w:br"); br.set(qn("w:type"), "page")
        run._r.append(br)


def text_of(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def find(body, start_text, after=0):
    for i, el in enumerate(body):
        if i >= after and el.tag == qn("w:p") and text_of(el).strip().startswith(start_text):
            return i
    raise KeyError(start_text)


def move_new_after(rep, anchor, build):
    """Gọi build() (thêm phần tử vào cuối thân văn bản) rồi chuyển các phần tử mới tới sau `anchor`."""
    before = len(rep.children())
    build()
    new = rep.children()[before - 1:-1]  # phần tử cuối là sectPr
    for el in reversed(new):
        anchor.addnext(el)
    return new[-1] if new else anchor


def add_row(table_el, values):
    rows = table_el.findall(qn("w:tr"))
    new = copy.deepcopy(rows[-1])
    for tc, value in zip(new.findall(qn("w:tc")), values):
        set_text(tc, value)
    rows[-1].addnext(new)
    return new


def insert_row_after(table_el, first_cell_prefix, values):
    for tr in table_el.findall(qn("w:tr")):
        if text_of(tr.findall(qn("w:tc"))[0]).strip().startswith(first_cell_prefix):
            new = copy.deepcopy(tr)
            for tc, value in zip(new.findall(qn("w:tc")), values):
                set_text(tc, value)
            tr.addnext(new)
            return new
    raise KeyError(first_cell_prefix)


rep = FinalReport(BASE)
body = rep.children()

# ---------------------------------------------------------------------------
# 1. Phần đầu: ngày ký, tóm tắt, abstract, chữ viết tắt
# ---------------------------------------------------------------------------
for el in body:
    if el.tag == qn("w:p") and "ngày 20 tháng 10 năm 2026" in text_of(el):
        set_text(el, text_of(el).replace("ngày 20 tháng 10 năm 2026", "ngày 14 tháng 11 năm 2026"))

TOM_TAT = [
    "Đề tài nghiên cứu việc dùng mô hình ngôn ngữ lớn (LLM) để phân loại yêu cầu HTTP thành yêu cầu bình thường hoặc một "
    "trong năm loại tấn công web, bằng học trong ngữ cảnh: đưa một số ví dụ có nhãn vào câu lệnh mà không huấn luyện lại "
    "mô hình. Câu hỏi trọng tâm là nên chọn ví dụ như thế nào, và việc ưu tiên ví dụ cùng nhãn với một nhãn dự đoán sơ bộ "
    "(label-aware reranking) có giúp LLM phân loại đúng hơn so với chỉ chọn theo độ tương đồng hay không.",
    "Thực nghiệm dùng bộ dữ liệu SR-BH 2020 (sáu lớp, 466.267 yêu cầu sau xử lý) và mô hình gpt-oss-20b (kiểm tra thêm "
    "gpt-oss-120b), so sánh có đối chứng 15 cách chọn ví dụ trên bốn tập đánh giá độc lập; cấu hình được khóa trên GitHub "
    "trước mỗi lần chạy tập test. Chọn bốn ví dụ giống yêu cầu nhất (B) cho kết quả cao hơn rõ so với không dùng ví dụ và "
    "dùng ví dụ cố định (gộp 600 yêu cầu: hơn 0,058 và 0,052 Macro-F1, p < 0,001). Xếp hạng lại theo nhãn dự đoán từ kNN "
    "hoặc LLM chỉ ngang B (gộp 900 yêu cầu), nhưng cao hơn B có ý nghĩa khi nhãn dự đoán luôn đúng (+0,026, p = 0,004). "
    "Sáu cách chọn ví dụ đã công bố không vượt B sau hiệu chỉnh Holm. Một bộ phân loại hồi quy logistic huấn luyện trên "
    "cùng 3.000 ví dụ cho kết quả ngang B ở hai tập và cao hơn B ở tập còn lại (gộp 900 yêu cầu: 0,890 so với 0,861).",
    "Đóng góp của đề tài gồm: số đo hiện tượng ví dụ giống nhất mang nhãn khác (khoảng 24% yêu cầu); bằng chứng rằng điểm "
    "nghẽn của cách chọn ví dụ theo nhãn là độ chính xác của nhãn dự đoán; phát hiện nhiễu nhãn ở lớp Normal của SR-BH "
    "2020; và một quy trình đánh giá có thể tái lập, có đo độ dao động của LLM (khoảng 0,01 Macro-F1). Đề tài không khẳng "
    "định LLM kèm ví dụ tốt hơn bộ phân loại có huấn luyện. Toàn bộ chi phí API khoảng 1,5–1,7 USD.",
]
ABSTRACT = [
    "This project studies the use of a large language model (LLM) to classify HTTP requests as normal or as one of five "
    "web attack types through in-context learning, where labelled examples are placed in the prompt without retraining "
    "the model. The central question is how the examples should be chosen, and whether preferring examples whose label "
    "matches a preliminary prediction (label-aware reranking) helps compared with similarity-only selection.",
    "Experiments use the SR-BH 2020 dataset (six classes, 466,267 requests after preprocessing) and gpt-oss-20b (checked "
    "with gpt-oss-120b), comparing 15 selection strategies on four independent evaluation sets, with every configuration "
    "locked on GitHub before touching test data. Choosing the four most similar examples (B) clearly beats zero-shot and "
    "fixed examples (pooled n = 600: +0.058 and +0.052 macro-F1, p < 0.001). Reranking with a kNN or LLM prior is on par "
    "with B (pooled n = 900), but with an always-correct prior it beats B significantly (+0.026, p = 0.004). Six published "
    "selection methods do not beat B after Holm correction. A logistic-regression classifier trained on the same 3,000 "
    "examples matches B on two test sets and exceeds it on the third (pooled n = 900: 0.890 vs 0.861).",
    "Contributions: a measured rate of similar-but-differently-labelled neighbours (about 24%); evidence that the "
    "bottleneck of label-aware selection is prior quality; the discovery of label noise in the Normal class of SR-BH "
    "2020; and a reproducible evaluation protocol that also measures the LLM's run-to-run variation (about 0.01 "
    "macro-F1). We do not claim that LLM prompting with examples outperforms a trained classifier. Total API cost was "
    "about 1.5-1.7 USD.",
]


def fill_summary(heading, paragraphs):
    """Thay các đoạn ngay dưới tiêu đề (kể cả dòng "(…Cần viết lại…)") bằng các đoạn mới, kiểu chữ nội dung."""
    body = rep.children()
    i = find(body, heading)
    old = []
    for el in body[i + 1:i + 10]:
        if el.tag != qn("w:p"):
            break
        text = text_of(el).strip()
        if not text:
            continue
        if text.isupper() or text.startswith(("MỤC LỤC", "ABSTRACT")):
            break
        old.append(el)
    move_new_after(rep, body[i], lambda: [rep.p(t) for t in paragraphs])
    for el in old:
        rep.body.remove(el)


fill_summary("TÓM TẮT", TOM_TAT)
fill_summary("ABSTRACT", ABSTRACT)
body = rep.children()
FULL_TEXT = "".join(text_of(el) for el in body)

abbr = next(el for el in body if el.tag == qn("w:tbl") and "Application Programming Interface" in text_of(el))
if "Edited Nearest Neighbor" not in text_of(abbr):
    insert_row_after(abbr, "CI", ["ENN", "Edited Nearest Neighbor, lọc ví dụ sai nhãn"])
if "Maximal Marginal Relevance" not in text_of(abbr):
    insert_row_after(abbr, "LLM", ["MMR", "Maximal Marginal Relevance"])

# ---------------------------------------------------------------------------
# 2. Chương 3: thêm công trình liên quan, hàng trong bảng 3.1 và 3.2, mô tả C-gated
# ---------------------------------------------------------------------------
body = rep.children()
# Bản nền của Katun đã có các phần bổ sung Chương 3 dưới đây; chỉ chèn khi chưa có để không bị trùng.
HAS_CH3_EXTRA = "Gần nhất với Pipeline C" in FULL_TEXT


def related_extra():
    rep.p("Gần nhất với Pipeline C là hướng dùng chính dự đoán của LLM cho yêu cầu cần phân loại để chọn ví dụ. "
          "Gao và cộng sự (2023) đề xuất ICL nhận biết sự mơ hồ: LLM đưa ra các nhãn ứng viên cho đầu vào, rồi hệ thống "
          "chọn ví dụ quanh ranh giới giữa các nhãn đó. MarginSel (Ambati và cộng sự, 2025) cũng dùng nhãn dự đoán "
          "zero-shot để chọn ví dụ khó, cùng nhãn ứng viên. Như vậy ý tưởng “đoán trước nhãn rồi chọn ví dụ theo nhãn” "
          "không phải do nhóm nghĩ ra đầu tiên; đóng góp của đề tài là kiểm chứng nó có đối chứng trong miền yêu cầu "
          "HTTP, nơi các công trình trên chưa thử.")
    rep.p("Vai trò của nhãn trong ví dụ vẫn đang được tranh luận. Min và cộng sự (2022) thấy thay nhãn đúng bằng nhãn "
          "ngẫu nhiên gần như không làm giảm kết quả; Yoo và cộng sự (2022) phản bác rằng nhãn đúng vẫn quan trọng khi "
          "đo kỹ hơn. Kết quả “nhãn dự đoán chỉ có lợi khi đủ chính xác” ở Chương 4 là một bằng chứng bổ sung cho tranh "
          "luận này.")
    rep.p("Cuối cùng, nhiều nghiên cứu cho thấy LLM gọi qua API không hoàn toàn tất định dù đặt temperature = 0: cùng "
          "một câu lệnh có thể cho câu trả lời khác nhau giữa các lần gọi (Ouyang và cộng sự, 2025; Atil và cộng sự, 2024). "
          "Vì vậy đề tài đo độ dao động này trực tiếp (mục 4.7) trước khi diễn giải các chênh lệch nhỏ.")


if not HAS_CH3_EXTRA:
    move_new_after(rep, body[find(body, "Xie và cộng sự (2025) đề xuất DemoShapley")], related_extra)
body = rep.children()
t31 = next(el for el in body if el.tag == qn("w:tbl") and "DemoShapley" in text_of(el))
if "MarginSel" not in text_of(t31):
  add_row(t31, ["Ambiguity-aware ICL (Gao và cộng sự, 2023); MarginSel (Ambati và cộng sự, 2025)",
              "Dùng nhãn LLM dự đoán cho đầu vào để chọn ví dụ",
              "Gần nhất với C; đề tài kiểm chứng trong miền HTTP."])
  add_row(t31, ["Min và cộng sự (2022); Yoo và cộng sự (2022)", "Vai trò của nhãn trong ví dụ",
              "Bằng chứng trái chiều; đề tài bổ sung bằng chứng có kiểm định."])
  add_row(t31, ["Ouyang và cộng sự (2025); Atil và cộng sự (2024)", "LLM không tất định ở temperature 0",
              "Cơ sở để đo độ dao động khi chạy lại."])

t32 = next(el for el in body if el.tag == qn("w:tbl") and "C-oracle" in text_of(el) and "kNN (k = 5)" in text_of(el))
if "C-gated" not in text_of(t32):
  insert_row_after(t32, "C-LLM", ["C-gated", "Như C-kNN nhưng chỉ xếp hạng lại khi ít nhất 70% phiếu kNN cùng một nhãn; "
                                "ngược lại chọn như B.", "1"])
HAS_GATED_TEXT = "Sau giữa kỳ, nhóm bổ sung" in FULL_TEXT


def gated_text():
    rep.p("Sau giữa kỳ, nhóm bổ sung [b]C-gated[/b]. Phân tích giữa kỳ cho thấy C chủ yếu làm hỏng những câu mà nhãn dự "
          "đoán sai, và nhãn dự đoán của kNN hay sai đúng ở những yêu cầu mà các láng giềng bất đồng với nhau. C-gated "
          "vì vậy chỉ cộng điểm theo nhãn khi kNN đủ tự tin (tỷ lệ phiếu của nhãn thắng ≥ 0,7), còn lại chọn ví dụ như "
          "B. Ý tưởng “chỉ quyết định khi đủ chắc chắn” mượn từ phân loại có lựa chọn (Geifman & El-Yaniv, 2017). "
          "Ngưỡng 0,7 được chọn trên validation và khóa trước khi chạy test.")


if not HAS_GATED_TEXT:
    move_new_after(rep, body[find(body, "C-oracle dùng nhãn nguồn")], gated_text)

# ---------------------------------------------------------------------------
# 3. Xóa Chương 4 cũ trở đi, viết lại Chương 4, 5 và tài liệu tham khảo
# ---------------------------------------------------------------------------
body = rep.children()
i_ch4 = find(body, "THỰC NGHIỆM")
start = i_ch4 - 1 if text_of(body[i_ch4 - 1]).strip() == "" else i_ch4
for el in body[start:-1]:
    if el.find(".//" + qn("w:sectPr")) is not None:
        raise RuntimeError("unexpected section break inside chapter 4+")
    rep.body.remove(el)
rep.chapter = 3

from chapter4 import write_chapter4  # noqa: E402
from chapter5 import write_chapter5, write_references  # noqa: E402

write_chapter4(rep, FIG, ART)
write_chapter5(rep)

from template_fixes import fix_captions, use_et_al  # noqa: E402

print("et al. replacements:", use_et_al(rep.doc))
print("captions fixed / sources split:", fix_captions(rep.doc))
write_references(rep)

missing = rep.resolve_refs()
if missing:
    raise RuntimeError(f"unresolved references: {missing}")
OUT.parent.mkdir(parents=True, exist_ok=True)
rep.doc.save(OUT)
print("Saved", OUT)
