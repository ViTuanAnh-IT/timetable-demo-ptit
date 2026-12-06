# -*- coding: utf-8 -*-
"""
Tool tạo "demo thời khóa biểu.pdf" từ trang Đăng ký học phần.

Cài đặt (1 lần):   pip install playwright reportlab
                   playwright install chromium
Chạy:              python tkb.py
Tool CHỈ lọc và đọc bảng, không bấm chọn/đăng ký môn nào.
"""
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from playwright.sync_api import sync_playwright
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

THU_MUC = Path(__file__).resolve().parent
FILE_URL = THU_MUC / "tkb_url.txt"
HO_SO = THU_MUC / "tkb_browser_profile"   # lưu phiên đăng nhập
FILE_PDF = THU_MUC / "demo.pdf"
SO_TIET = 20
# Giờ bắt đầu: tiết 1-16 cách nhau 1 giờ (07:00 → 22:00), tiết 17-20 cách nhau 6 phút
GIO_TIET = [f"{h:02d}:00" for h in range(7, 23)] + ["22:06", "22:12", "22:18", "22:24"]


def gio_ket_thuc(tiet):
    if tiet <= 15:
        return f"{6 + tiet:02d}:50"
    return GIO_TIET[tiet] if tiet < SO_TIET else "22:30"


# ───────────────────────── Đọc trang web ─────────────────────────
# Lấy vị trí các cột của bảng "Danh sách môn học mở đăng ký" rồi đọc từng dòng.
# Ghép ô với cột theo tọa độ ngang nên không phụ thuộc tên class của trang.
JS_DOC_BANG = r"""
() => {
  const chuan = s => (s || '').normalize('NFC').replace(/[↑↓⇅]/g, '')
      .replace(/\s+/g, ' ').trim().toLowerCase().replace('khoá', 'khóa');
  const hien = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const th = [...document.querySelectorAll('th, td, [role=columnheader]')]
      .find(e => hien(e) && chuan(e.innerText) === 'thời khóa biểu');
  if (!th) return null;
  const hang = th.closest('tr, [role=row]');
  if (!hang) return null;
  const cot = {};
  for (const c of hang.children) {
    const r = c.getBoundingClientRect();
    cot[chuan(c.innerText)] = [r.left, r.right, r.bottom];
  }
  const o_loc = {};
  document.querySelectorAll('[data-tkb]').forEach(e => e.removeAttribute('data-tkb'));
  for (const [ten, khoa] of [['mã mh', 'ma'], ['nhóm', 'nhom']]) {
    if (!cot[ten]) return null;
    const [trai, phai, duoi] = cot[ten];
    const ds = [...document.querySelectorAll('input')].filter(i => {
      const r = i.getBoundingClientRect(), x = (r.left + r.right) / 2;
      return hien(i) && x > trai && x < phai && r.top >= duoi - 3;
    }).sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
    if (!ds.length) return null;
    ds[0].setAttribute('data-tkb', khoa);
    o_loc[khoa] = true;
  }
  const dong = [];
  for (const tr of document.querySelectorAll('tr, [role=row]')) {
    const d = {};
    for (const c of tr.children) {
      const r = c.getBoundingClientRect(), x = (r.left + r.right) / 2;
      for (const [ten, [trai, phai]] of Object.entries(cot))
        if (ten && x > trai && x < phai) d[ten] = c.innerText.normalize('NFC').trim();
    }
    if (/Thứ|Chủ|CN/i.test(d['thời khóa biểu'] || '') && /tiết\s*\d/i.test(d['thời khóa biểu'])) dong.push(d);
  }
  return {dong};
}
"""


def doc_bang(page):
    try:
        return page.evaluate(JS_DOC_BANG)
    except Exception:          # trang đang chuyển hướng / tải lại
        return None


def cho_bang(page):
    """Đợi bảng xuất hiện; nếu chưa thấy thì để người dùng tự đăng nhập."""
    while True:
        for _ in range(20):
            if doc_bang(page) is not None:
                return True
            time.sleep(0.5)
        tl = input("\nChưa thấy bảng môn học. Hãy đăng nhập và mở trang 'Đăng ký môn học' "
                   "trong cửa sổ trình duyệt,\nrồi nhấn Enter (gõ q để bỏ qua): ")
        if tl.strip().lower() == "q":
            (THU_MUC / "loi_trang.html").write_text(page.content(), encoding="utf-8")
            print("Đã lưu loi_trang.html (có thông tin cá nhân của bạn) để kiểm tra lỗi.")
            return False


def so_sanh_so(a, b):
    a, b = a.strip(), b.strip()
    return int(a) == int(b) if a.isdigit() and b.isdigit() else a.upper() == b.upper()


def tim_lop(page, ma, nhom, to=None):
    """Tìm lớp; nếu không thấy (trang hay bị mất dữ liệu) thì tải lại trang và tìm thêm 1 lần."""
    kq = tim_mot_lan(page, ma, nhom, to)
    if not kq:
        print("  Không thấy kết quả, đang tải lại trang rồi thử lại ...")
        try:
            page.reload()
        except Exception:
            pass
        if cho_bang(page):
            kq = tim_mot_lan(page, ma, nhom, to)
    return kq


def tim_mot_lan(page, ma, nhom, to=None, cho_toi_da=10):
    """Điền MÃ MH + NHÓM rồi trả về các dòng khớp chính xác."""
    if doc_bang(page) is None and not cho_bang(page):
        return []
    page.fill('input[data-tkb="ma"]', ma)
    page.fill('input[data-tkb="nhom"]', nhom)
    page.press('input[data-tkb="nhom"]', "Enter")

    truoc, het_gio = None, time.time() + cho_toi_da
    while time.time() < het_gio:
        time.sleep(0.7)
        kq = doc_bang(page)
        if kq is None:
            continue
        khop = [d for d in kq["dong"]
                if d.get("mã mh", "").upper() == ma
                and so_sanh_so(d.get("nhóm", ""), nhom)
                and (to is None or so_sanh_so(d.get("tổ", ""), to))]
        if khop and khop == truoc:     # kết quả đã ổn định
            return khop
        truoc = khop
    return truoc or []


# ───────────────────────── Xử lý dữ liệu ─────────────────────────
MAU_LICH = re.compile(
    r"(?:Thứ\s*(?P<thu>[2-8])|(?P<cn>Chủ\s*nhật|CN))\s*,\s*"
    r"tiết\s*(?P<dau>\d+)\D{0,12}?(?P<cuoi>\d+)\s*,\s*"
    r"(?:GV\s*(?P<gv>[^,\n]*?)\s*,\s*)?"
    r"(?P<tu>\d{1,2}/\d{1,2}/\d{2,4})(?:\s*đến\s*(?P<den>\d{1,2}/\d{1,2}/\d{2,4}))?",
    re.IGNORECASE)


def doi_ngay(s):
    return datetime.strptime(s, "%d/%m/%y" if len(s.split("/")[2]) == 2 else "%d/%m/%Y").date()


def phan_tich_lich(chuoi):
    """Trả về danh sách buổi học; thứ: 0 = Thứ 2 ... 6 = Chủ nhật."""
    chuoi = unicodedata.normalize("NFC", chuoi)
    ds = []
    for m in MAU_LICH.finditer(chuoi):
        thu = 6 if m["cn"] or m["thu"] == "8" else int(m["thu"]) - 2
        dau, cuoi = int(m["dau"]), int(m["cuoi"])
        if not 1 <= dau <= cuoi <= SO_TIET:
            continue
        tu = doi_ngay(m["tu"])
        den = doi_ngay(m["den"]) if m["den"] else tu
        ngay = tu + timedelta(days=(thu - tu.weekday()) % 7)
        cac_ngay = []
        while ngay <= den:
            cac_ngay.append(ngay)
            ngay += timedelta(days=7)
        ds.append(dict(thu=thu, dau=dau, cuoi=cuoi, gv=(m["gv"] or "").strip(),
                       tu=tu, den=den, ngay=cac_ngay))
    so_dong = len(re.findall(r"tiết\s*\d", chuoi, re.IGNORECASE))
    if so_dong != len(ds):
        print(f"  ⚠ CẢNH BÁO: có {so_dong} dòng lịch nhưng chỉ đọc được {len(ds)}. Hãy đối chiếu lại trên web.")
    return ds


def tim_trung_lich(mon_hoc):
    buoi = [(m, b) for m in mon_hoc for b in m["lich"]]
    trung = []
    for i, (m1, b1) in enumerate(buoi):
        for m2, b2 in buoi[i + 1:]:
            if m1 is m2 or b1["dau"] > b2["cuoi"] or b2["dau"] > b1["cuoi"]:
                continue
            chung = sorted(set(b1["ngay"]) & set(b2["ngay"]))
            if chung:
                trung.append((m1, m2, b1["thu"], max(b1["dau"], b2["dau"]),
                              min(b1["cuoi"], b2["cuoi"]), chung))
    return trung


def ten_thu(thu):
    return "Chủ Nhật" if thu == 6 else f"Thứ {thu + 2}"


# ───────────────────────── Xuất PDF ─────────────────────────
def nap_font():
    cap = [("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
           ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
           ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
    for thuong, dam in cap:
        if Path(thuong).exists() and Path(dam).exists():
            pdfmetrics.registerFont(TTFont("VN", thuong))
            pdfmetrics.registerFont(TTFont("VNB", dam))
            pdfmetrics.registerFontFamily("VN", normal="VN", bold="VNB", italic="VN", boldItalic="VNB")
            return
    raise SystemExit("Không tìm thấy font tiếng Việt (Arial/DejaVu).")


DO = colors.HexColor("#AD171C")
XANH = colors.HexColor("#D0E2FF")
VANG = colors.HexColor("#FFE3A3")
LUOI = colors.HexColor("#DDDDDD")


def chu_vua_o(c, html, x, y, rong, cao):
    """Viết đoạn chữ vào ô, tự giảm cỡ chữ cho đến khi vừa."""
    co = 9.5
    while True:
        p = Paragraph(html, ParagraphStyle("o", fontName="VN", fontSize=co, leading=co * 1.18))
        _, h = p.wrap(rong - 6, cao)
        if h <= cao - 4 or co <= 3.5:
            break
        co -= 0.25
    p.drawOn(c, x + 3, y + cao - 2 - h)


def xep_lan(buoi):
    """Các buổi trùng tiết trong cùng ngày được đặt cạnh nhau."""
    buoi = sorted(buoi, key=lambda x: (x[1]["dau"], x[1]["cuoi"]))
    cum, het, ket_qua = [], 0, []

    def dong_cum():
        lan_cuoi, gan = [], []
        for m, b in cum:
            i = next((i for i, c in enumerate(lan_cuoi) if c < b["dau"]), len(lan_cuoi))
            lan_cuoi[i:i + 1] = [b["cuoi"]]
            gan.append((m, b, i))
        ket_qua.extend((m, b, i, len(lan_cuoi)) for m, b, i in gan)

    for m, b in buoi:
        if cum and b["dau"] > het:
            dong_cum()
            cum = []
        cum.append((m, b))
        het = max(b["cuoi"], het) if len(cum) > 1 else b["cuoi"]
    if cum:
        dong_cum()
    return ket_qua


def tao_pdf(mon_hoc, duong_dan):
    nap_font()
    tat_ca = [d for m in mon_hoc for b in m["lich"] for d in b["ngay"]]
    if not tat_ca:
        print("Không có buổi học nào để vẽ.")
        return
    thu_hai = lambda d: d - timedelta(days=d.weekday())
    tuan, cuoi_cung = thu_hai(min(tat_ca)), thu_hai(max(tat_ca))
    tong = (cuoi_cung - tuan).days // 7 + 1

    W, H = landscape(A3)
    c = canvas.Canvas(str(duong_dan), pagesize=(W, H))
    le, cot_tiet, cao_dau = 24, 50, 30
    rong_ngay = (W - 2 * le - 2 * cot_tiet) / 7
    dinh = H - 52

    for so in range(1, tong + 1):
        ngay_tuan = [tuan + timedelta(days=i) for i in range(7)]
        trong_tuan = [[(m, b) for m in mon_hoc for b in m["lich"] if ngay in b["ngay"]]
                      for ngay in ngay_tuan]

        c.setFillColor(DO)
        c.setFont("VNB", 16)
        c.drawString(le, H - 34, f"THỜI KHÓA BIỂU - Tuần {so}/{tong}  "
                                 f"({ngay_tuan[0]:%d/%m/%Y} đến {ngay_tuan[6]:%d/%m/%Y})")
        if not any(trong_tuan):
            c.drawRightString(W - le, H - 34, "Không có lịch học")

        # hàng có môn học thì cao hơn, giống ảnh mẫu
        ban = {t for ds in trong_tuan for _, b in ds for t in range(b["dau"], b["cuoi"] + 1)}
        trong_so = [2.6 if t in ban else 1 for t in range(1, SO_TIET + 1)]
        don_vi = min((dinh - cao_dau - le) / sum(trong_so), 36)
        cao = [w * don_vi for w in trong_so]
        y_tren = [dinh - cao_dau]
        for h in cao:
            y_tren.append(y_tren[-1] - h)
        day = y_tren[-1]

        c.setStrokeColor(LUOI)
        c.setLineWidth(0.7)
        for i, ngay in enumerate(ngay_tuan):
            x = le + cot_tiet + i * rong_ngay
            c.rect(x, dinh - cao_dau, rong_ngay, cao_dau)
            c.setFillColor(colors.black)
            c.setFont("VNB", 11)
            c.drawCentredString(x + rong_ngay / 2, dinh - 19, f"{ten_thu(i)}  ({ngay:%d/%m/%Y})")
            for t in range(SO_TIET):
                c.rect(x, y_tren[t + 1], rong_ngay, cao[t])

        for t in range(SO_TIET):
            for x, nhan in ((le, f"Tiết {t + 1}"), (W - le - cot_tiet, GIO_TIET[t])):
                c.setFillColor(DO)
                c.setStrokeColor(colors.white)
                c.rect(x, y_tren[t + 1], cot_tiet, cao[t], fill=1)
                c.setFillColor(colors.white)
                c.setFont("VNB", 10)
                c.drawCentredString(x + cot_tiet / 2, y_tren[t + 1] + cao[t] / 2 - 3.5, nhan)

        for i, ds in enumerate(trong_tuan):
            for m, b, lan, so_lan in xep_lan(ds):
                rong = rong_ngay / so_lan
                x = le + cot_tiet + i * rong_ngay + lan * rong
                y, h = y_tren[b["cuoi"]], y_tren[b["dau"] - 1] - y_tren[b["cuoi"]]
                c.setFillColor(VANG if so_lan > 1 else XANH)
                c.setStrokeColor(DO)
                c.rect(x, y, rong, h, fill=1)
                phong = m["phong"] if m["phong"] not in ("", "-") else "Chưa có"
                if m["co_so"] not in ("", "-"):
                    phong += f" ({m['co_so']})"
                to = f" - Tổ: {m['to']}" if m["to"] not in ("", "-") else ""
                chu_vua_o(c, (
                    f"<b>{escape(m['ten'])} ({escape(m['ma'])})</b><br/>"
                    f"<b>Nhóm:</b> {escape(m['nhom'] + to)}<br/>"
                    f"<b>Phòng:</b> {escape(phong)}<br/>"
                    f"<b>GV:</b> {escape(b['gv'] or 'Chưa có')}<br/>"
                    f"<b>{GIO_TIET[b['dau'] - 1]} → {gio_ket_thuc(b['cuoi'])}</b>"
                    + ("<br/><font color='#AD171C'><b>TRÙNG LỊCH</b></font>" if so_lan > 1 else "")
                ), x, y, rong, h)

        c.setStrokeColor(DO)
        c.rect(le, day, W - 2 * le, dinh - day)
        c.showPage()
        tuan += timedelta(days=7)

    c.save()
    print(f"\n✔ Đã tạo file ({tong} trang/tuần): {duong_dan}")


# ───────────────────────── Dòng lệnh ─────────────────────────
def tach_lenh(dong):
    """'BAS1122-01, INT1306-06' -> [('BAS1122','01',None), ...]; dạng MÃ-NHÓM-TỔ cũng được."""
    ds, loi = [], []
    for muc in re.split(r"[\s,;]+", dong.strip()):
        if not muc:
            continue
        m = re.fullmatch(r"([A-Za-z]{2,5}\d{3,5}[A-Za-z]*)-(\d{1,3})(?:-(\d{1,3}))?", muc)
        if not m:
            loi.append(muc)
            continue
        item = (m[1].upper(), m[2].zfill(2), m[3])
        if item not in ds:
            ds.append(item)
    return ds, loi


def xu_ly(page, yeu_cau):
    mon_hoc, thieu = [], []
    for ma, nhom, to in yeu_cau:
        print(f"\nĐang tìm {ma} - nhóm {nhom} ...")
        dong = tim_lop(page, ma, nhom, to)
        if not dong:
            print("  ✘ Không tìm thấy. Kiểm tra lại mã/nhóm hoặc ô 'Điều kiện lọc' trên web.")
            thieu.append(f"{ma}-{nhom}")
            continue
        if len(dong) > 1:
            print("  Nhóm này có nhiều tổ:")
            for i, d in enumerate(dong, 1):
                print(f"   [{i}] Tổ {d.get('tổ', '-')}: " + d["thời khóa biểu"].replace("\n", " | "))
            chon = input("  Chọn số thứ tự: ").strip()
            if not (chon.isdigit() and 1 <= int(chon) <= len(dong)):
                thieu.append(f"{ma}-{nhom}")
                continue
            dong = [dong[int(chon) - 1]]
        d = dong[0]
        mon = dict(ma=ma, nhom=d.get("nhóm", nhom), to=d.get("tổ", "-"),
                   ten=" ".join(d.get("tên môn học", "").split()),
                   tc=d.get("số tc", "?"), lop="".join(d.get("lớp", "").split()),
                   phong=d.get("phòng", "-"), co_so=d.get("cơ sở", "-"))
        print(f"  Tên môn học : {mon['ten']}")
        print(f"  Số tín chỉ  : {mon['tc']}")
        print(f"  Lớp         : {mon['lop']}")
        print(f"  Còn lại     : {d.get('còn lại', '?')}")
        print("  Thời khóa biểu:")
        for dong_lich in d["thời khóa biểu"].splitlines():
            if dong_lich.strip():
                print(f"     - {dong_lich.strip()}")
        mon["lich"] = phan_tich_lich(d["thời khóa biểu"])
        mon_hoc.append(mon)

    if thieu:
        print(f"\nThiếu thông tin: {', '.join(thieu)} → chưa tạo PDF. Hãy nhập lại cả danh sách.")
        return

    tc = sum(int(m["tc"]) for m in mon_hoc if m["tc"].isdigit())
    print(f"\nTổng: {len(mon_hoc)} môn, {tc} tín chỉ")
    ma_mon = [m["ma"] for m in mon_hoc]
    for ma in sorted({x for x in ma_mon if ma_mon.count(x) > 1}):
        print(f"⚠ Bạn đang chọn nhiều nhóm của cùng môn {ma}.")
    trung = tim_trung_lich(mon_hoc)
    for m1, m2, thu, dau, cuoi, ngay in trung:
        print(f"⚠ TRÙNG LỊCH: {m1['ma']}-{m1['nhom']} và {m2['ma']}-{m2['nhom']}, {ten_thu(thu)}, "
              f"tiết {dau}-{cuoi}, {len(ngay)} buổi (từ {ngay[0]:%d/%m/%Y})")
    if not trung:
        print("✔ Không trùng lịch.")
    try:
        tao_pdf(mon_hoc, FILE_PDF)
        mo_file(FILE_PDF)
    except PermissionError:
        print("Không ghi được PDF: hãy đóng file 'demo thời khóa biểu.pdf' đang mở rồi chạy lại.")


def mo_file(duong_dan):
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(duong_dan))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(duong_dan)])
        else:
            subprocess.Popen(["xdg-open", str(duong_dan)])
    except Exception as e:
        print("Không tự mở được file PDF:", e)


def mo_trinh_duyet(p):
    tuy_chon = dict(headless=False, viewport={"width": 1500, "height": 800})
    try:
        return p.chromium.launch_persistent_context(str(HO_SO), **tuy_chon)
    except Exception:   # chưa 'playwright install' thì dùng Edge/Chrome có sẵn
        for kenh in ("msedge", "chrome"):
            try:
                return p.chromium.launch_persistent_context(str(HO_SO), channel=kenh, **tuy_chon)
            except Exception:
                pass
        raise


def main():
    for luong in (sys.stdout, sys.stderr):
        luong.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) > 1:
        url = sys.argv[1]
    elif FILE_URL.exists():
        url = FILE_URL.read_text(encoding="utf-8").strip()
    else:
        url = input("Dán địa chỉ (URL) trang Đăng ký môn học: ").strip()
    if "://" not in url:
        url = "https://" + url
    FILE_URL.write_text(url, encoding="utf-8")

    with sync_playwright() as p:
        ctx = mo_trinh_duyet(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url)
        cho_bang(page)
        print("\nNhập MÃ MÔN-NHÓM, cách nhau bằng dấu cách. Ví dụ: BAS1122-01 INT1306-06")
        print("Gõ 'thoat' để kết thúc.")
        while True:
            try:
                dong = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if dong.lower() in ("thoat", "thoát", "exit", "q"):
                break
            yeu_cau, loi = tach_lenh(dong)
            if loi:
                print("Sai định dạng:", ", ".join(loi), "(đúng: BAS1122-01)")
                continue
            if yeu_cau:
                try:
                    xu_ly(page, yeu_cau)
                except Exception as e:
                    print("Lỗi:", e)
        ctx.close()


if __name__ == "__main__":
    main()
