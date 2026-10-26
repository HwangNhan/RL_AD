# -*- coding: utf-8 -*-
"""
Script tạo file Word Báo cáo Khóa luận / Đề tài Nghiên cứu Khoa học
Chuẩn format Đại học FPT (Chuyên ngành An toàn Thông tin - Information Assurance)
Đề tài: Ứng dụng Học Tăng Cường (Reinforcement Learning) trong Xác định Đường Tấn Công
        và Nút Thắt Bảo Mật trong Môi Trường Active Directory (RL-ADPath)
"""

import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

OUTPUT_FILE = Path(r"c:\Users\NguyenNhan\Desktop\A1\Bao_Cao_Luan_Van_RL_ADPath_FPT_University.docx")

def set_cell_background(cell, fill_hex):
    """Set background color of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=120, bottom=120, left=150, right=150):
    """Set internal padding for table cells (in twips: 20 twips = 1 pt)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    """Set subtle gray borders for a table."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def add_callout(doc, text, title="GHI CHÚ QUAN TRỌNG / KEY TAKEAWAY", border_color="1B365D", bg_color="F0F4F8"):
    """Add a stylized callout box."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Inches(6.5)
    
    cell = tbl.cell(0, 0)
    set_cell_background(cell, bg_color)
    set_cell_margins(cell, top=160, bottom=160, left=200, right=160)
    
    # Left border only
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color}"/>'
        f'<w:top w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:bottom w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    run_t = p.add_run(f"📌 {title}\n")
    run_t.bold = True
    run_t.font.name = "Times New Roman"
    run_t.font.size = Pt(11)
    run_t.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    
    run_b = p.add_run(text)
    run_b.font.name = "Times New Roman"
    run_b.font.size = Pt(10.5)
    run_b.font.italic = True
    run_b.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50)
    
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

def format_heading(doc, text, level):
    h = doc.add_heading(text, level=level)
    h.paragraph_format.keep_with_next = True
    for r in h.runs:
        r.font.name = "Times New Roman"
        if level == 1:
            r.font.size = Pt(16)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D) # Deep Navy
            h.paragraph_format.space_before = Pt(18)
            h.paragraph_format.space_after = Pt(8)
        elif level == 2:
            r.font.size = Pt(13.5)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50) # Slate
            h.paragraph_format.space_before = Pt(14)
            h.paragraph_format.space_after = Pt(6)
        elif level == 3:
            r.font.size = Pt(12)
            r.font.bold = True
            r.font.italic = True
            r.font.color.rgb = RGBColor(0x34, 0x49, 0x5E)
            h.paragraph_format.space_before = Pt(10)
            h.paragraph_format.space_after = Pt(4)
    return h

def add_p(doc, text, bold_prefix="", italic=False, space_after=6, space_before=0, line_spacing=1.15):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.name = "Times New Roman"
        r_pre.font.size = Pt(12)
        r_pre.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(12)
    r.font.italic = italic
    r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    return p

def create_styled_table(doc, headers, data, col_widths=None):
    table = doc.add_table(rows=len(data) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    
    # Header Row
    hdr_cells = table.rows[0].cells
    for i, title in enumerate(headers):
        hdr_cells[i].text = title
        set_cell_background(hdr_cells[i], "1B365D")
        set_cell_margins(hdr_cells[i], top=140, bottom=140, left=140, right=140)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in p.runs:
            r.font.name = "Times New Roman"
            r.font.size = Pt(10.5)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            
    # Data Rows
    for row_idx, row_data in enumerate(data):
        row_cells = table.rows[row_idx + 1].cells
        bg_col = "F8FAFC" if row_idx % 2 == 1 else "FFFFFF"
        for col_idx, cell_value in enumerate(row_data):
            row_cells[col_idx].text = str(cell_value)
            set_cell_background(row_cells[col_idx], bg_col)
            set_cell_margins(row_cells[col_idx], top=100, bottom=100, left=120, right=120)
            p = row_cells[col_idx].paragraphs[0]
            # Center if short or number
            if any(char.isdigit() for char in str(cell_value)) and len(str(cell_value)) <= 15:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for r in p.runs:
                r.font.name = "Times New Roman"
                r.font.size = Pt(10.5)
                r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
                
    if col_widths:
        for row in table.rows:
            for idx, width in enumerate(col_widths):
                row.cells[idx].width = Inches(width)
                
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    return table

def build_full_thesis_document():
    doc = Document()
    
    # Page setup: Standard A4, 1 inch margins
    sections = doc.sections
    for section in sections:
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    print("Đang tạo Trang Bìa chuẩn FPT University...")
    # =========================================================================
    # TRANG BÌA (TITLE PAGE)
    # =========================================================================
    p_uni = doc.add_paragraph()
    p_uni.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_uni = p_uni.add_run("TRƯỜNG ĐẠI HỌC FPT\nKHOA CÔNG NGHỆ THÔNG TIN\nCHUYÊN NGÀNH AN TOÀN THÔNG TIN (IA)\n")
    r_uni.bold = True
    r_uni.font.name = "Times New Roman"
    r_uni.font.size = Pt(14)
    r_uni.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    
    p_star = doc.add_paragraph()
    p_star.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_star.paragraph_format.space_after = Pt(40)
    r_star = p_star.add_run("------------------ *** ------------------")
    r_star.font.color.rgb = RGBColor(0x7F, 0x8C, 0x8D)

    p_thesis = doc.add_paragraph()
    p_thesis.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_th = p_thesis.add_run("BÁO CÁO KHÓA LUẬN TỐT NGHIỆP ĐẠI HỌC\n(RESEARCH THESIS REPORT)\n")
    r_th.bold = True
    r_th.font.name = "Times New Roman"
    r_th.font.size = Pt(16)
    r_th.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B) # Dark Red Accent

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(20)
    p_title.paragraph_format.space_after = Pt(40)
    r_title = p_title.add_run(
        "ỨNG DỤNG HỌC TĂNG CƯỜNG (REINFORCEMENT LEARNING)\n"
        "TRONG XÁC ĐỊNH ĐƯỜNG TẤN CÔNG VÀ NÚT THẮT BẢO MẬT\n"
        "TRONG MÔI TRƯỜNG ACTIVE DIRECTORY\n"
        "(HỆ THỐNG RL-ADPATH)"
    )
    r_title.bold = True
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(18)
    r_title.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    p_info = doc.add_paragraph()
    p_info.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_info.paragraph_format.space_before = Pt(60)
    p_info.paragraph_format.line_spacing = 1.3
    r_info = p_info.add_run(
        "Giảng viên hướng dẫn:  Hội đồng Chuyên ngành An toàn Thông tin\n"
        "Sinh viên thực hiện:  Nhóm Nghiên cứu Đề tài RL-ADPath\n"
        "Chuyên ngành:         An toàn Thông tin (Information Assurance - IA)\n"
        "Mã đề tài:            RLADPATH-RESEARCH-2026\n"
        "Mã nguồn & Artifact:  Local Private Research Environment (v0.2.0)\n"
    )
    r_info.font.name = "Times New Roman"
    r_info.font.size = Pt(13)
    r_info.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50)

    p_foot = doc.add_paragraph()
    p_foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_foot.paragraph_format.space_before = Pt(80)
    r_foot = p_foot.add_run("HÀ NỘI / TP. HỒ CHÍ MINH - THÁNG 10 / 2026")
    r_foot.font.name = "Times New Roman"
    r_foot.font.size = Pt(12)
    r_foot.bold = True
    r_foot.font.color.rgb = RGBColor(0x7F, 0x8C, 0x8D)

    doc.add_page_break()

    print("Đang tạo Abstract & Tóm tắt nghiên cứu...")
    # =========================================================================
    # ABSTRACT / TÓM TẮT ĐỀ TÀI
    # =========================================================================
    format_heading(doc, "TÓM TẮT NGHIÊN CỨU (ABSTRACT)", level=1)
    
    add_p(doc, 
        "Active Directory (AD) là dịch vụ thư mục cốt lõi của hơn 90% doanh nghiệp toàn cầu thuộc danh sách Fortune 1000, "
        "đóng vai trò xác thực và phân quyền tập trung cho toàn bộ hạ tầng công nghệ thông tin. Tuy nhiên, do tính chất tích lũy "
        "quyền hạn lịch sử, sự phức tạp của cơ chế Access Control List (ACL) và cấu trúc lồng nhau của các Nhóm người dùng (Nested Groups), "
        "các môi trường AD thường tồn tại vô số 'đường tấn công ngầm' (Identity Attack Paths) cho phép tin tặc leo thang đặc quyền từ "
        "một tài khoản thông thường lên quyền Quản trị miền (Domain Admins / Enterprise Admins).",
        bold_prefix="Bối cảnh & Đặt vấn đề: "
    )
    
    add_p(doc,
        "Các phương pháp tìm kiếm đồ thị truyền thống như Breadth-First Search (BFS) hay Dijkstra tĩnh bộc lộ nhiều điểm hạn chế: "
        "chúng chỉ tối ưu hóa số bước nhảy hình học hoặc chi phí tĩnh, không thể thích ứng với sự thay đổi trạng thái động của hệ thống "
        "(Dynamic State Accumulation - như việc chiếm quyền điều khiển sẽ tích lũy các Token và Session mới), đồng thời tạo ra độ trễ "
        "tính toán lớn (Search Overhead) khi phải duyệt lại đồ thị hàng chục nghìn đỉnh mỗi khi có cập nhật. Nghiên cứu này đề xuất "
        "hệ sinh thái RL-ADPath, ứng dụng Học Tăng Cường (Reinforcement Learning - thuật toán Q-Learning với hàm thưởng định hình rủi ro R1 và R3) "
        "kết hợp mô hình môi trường Quá trình Quyết định Markov (MDP).",
        bold_prefix="Phương pháp tiếp cận: "
    )
    
    add_p(doc,
        "Hệ thống đã được thực nghiệm nghiêm ngặt trên cả môi trường Lab thực tế (Snapshot A3 với công cụ thu thập SharpHound v2.16.0) "
        "và bộ dữ liệu chuẩn hóa quốc tế ADSynth (1,109 đỉnh, 5,415 cạnh, 32,321 hành động tiềm năng). Kết quả chứng minh: "
        "(1) Tác tử Q-Learning hội tụ thành công về chính sách tối ưu (Q*), đạt độ dài bước ngắn nhất ngang bằng giới hạn lý thuyết của BFS; "
        "(2) Tốc độ suy luận trực tuyến (Online Inference Latency) của Q-Learning đạt 0.25 ms, nhanh hơn 7.4 lần so với BFS (1.85 ms), "
        "tương ứng mức giảm 86.5% độ trễ; (3) Dưới mục tiêu hàm thưởng nhận thức rủi ro (R3 Security-Aware), tác tử giảm 90.9% nguy cơ "
        "bị hệ thống SIEM/EDR phát hiện; (4) Hai nhóm đối chứng âm (Bảng Q chưa học và Hành động Ngẫu nhiên) đều thất bại 100% với điểm phạt "
        "tối đa (-10.0), chứng minh quá trình học tập là thực chất và không tầm thường; (5) Thuật toán phát hiện Nút thắt bảo mật (Choke-Point) "
        "cho phép khóa chặn toàn bộ các nhánh tấn công, đạt hiệu quả triệt tiêu rủi ro 100% (Remediation Mitigation Rate).",
        bold_prefix="Kết quả thực nghiệm: "
    )

    add_p(doc,
        "Active Directory Security, Identity Attack Path, Reinforcement Learning, Q-Learning, Markov Decision Process (MDP), "
        "Choke-Point Identification, SharpHound, BloodHound, Remediation.",
        bold_prefix="Từ khóa (Keywords): ",
        italic=True
    )

    add_callout(doc, 
        "Hệ thống RL-ADPath đạt độ trễ suy luận 0.25 ms (nhanh gấp 7.4 lần BFS), giảm 90.9% rủi ro bị giám sát phát hiện, "
        "và thuật toán Choke-Point triệt tiêu 100% đường tấn công leo quyền trên đồ thị mô phỏng.",
        title="TÓM TẮT ĐIỂM SÁNG KHOA HỌC CỦA ĐỀ TÀI"
    )

    doc.add_page_break()

    print("Đang tạo Chương 1: Giới thiệu đề tài...")
    # =========================================================================
    # CHƯƠNG 1: GIỚI THIỆU ĐỀ TÀI (INTRODUCTION)
    # =========================================================================
    format_heading(doc, "CHƯƠNG 1: GIỚI THIỆU ĐỀ TÀI (INTRODUCTION)", level=1)
    
    format_heading(doc, "1.1 Bối cảnh nghiên cứu (Research Background)", level=2)
    add_p(doc,
        "Trong hạ tầng công nghệ thông tin hiện đại của các tổ chức doanh nghiệp và cơ quan chính phủ, Microsoft Active Directory (AD) "
        "và Azure Active Directory (nay là Microsoft Entra ID) đóng vai trò là 'trái tim' của hệ thống định danh và kiểm soát truy cập. "
        "AD chịu trách nhiệm xác thực danh tính người dùng, máy trạm, máy chủ và thực thi các chính sách phân quyền thông qua giao thức "
        "Kerberos, NTLM và LDAP. Tuy nhiên, sau nhiều năm vận hành, các hệ thống AD thường tích lũy một lượng khổng lồ các cấu hình sai sót "
        "(Misconfigurations), quyền hạn dư thừa (Excessive Privileges), và các mối quan hệ ủy quyền chéo phức tạp."
    )
    add_p(doc,
        "Theo các báo cáo an toàn thông tin toàn cầu từ Mandiant, CrowdStrike và Microsoft, hơn 80% các cuộc tấn công mạng quy mô lớn, "
        "đặc biệt là các chiến dịch tấn công có chủ đích (APT) và mã độc tống tiền (Ransomware), đều khai thác các mắt xích yếu trong AD "
        "để thực hiện di chuyển ngang (Lateral Movement) và leo thang đặc quyền (Privilege Escalation). Kẻ tấn công ban đầu chỉ cần kiểm soát "
        "một tài khoản người dùng bình thường (qua tấn công Phishing hoặc lộ lọt mật khẩu), sau đó lần theo chuỗi quan hệ ủy quyền để chiếm đoạt "
        "nhóm Quản trị miền (Domain Admins), từ đó vô hiệu hóa toàn bộ cơ chế bảo vệ của tổ chức."
    )

    format_heading(doc, "1.2 Tuyên bố bài toán (Problem Statement)", level=2)
    add_p(doc,
        "Mặc dù các công cụ trinh sát đồ thị nổi tiếng như BloodHound và SharpHound đã hỗ trợ đắc lực trong việc xuất đồ thị quan hệ AD, "
        "việc phân tích và xử lý đồ thị này hiện đang đối mặt với 3 thách thức học thuật và thực tiễn nghiêm trọng:",
        bold_prefix="Vấn đề nghiên cứu: "
    )
    add_p(doc,
        "1. Tính tích lũy trạng thái động (Dynamic State Accumulation): Các thuật toán đồ thị truyền thống như BFS, Dijkstra chỉ xem xét "
        "các cạnh tĩnh cố định trên đồ thị. Tuy nhiên, trong thực tế an toàn mạng, việc chiếm quyền kiểm soát một Node (User hay Computer) "
        "sẽ mang lại cho kẻ tấn công các đặc quyền mới, vé Kerberos (TGT/TGS), và quyền thành viên nhóm gián tiếp, làm thay đổi tập hành động "
        "khả thi ở các bước tiếp theo. Đồ thị tĩnh không phản ánh được tính phi tuyến này."
    )
    add_p(doc,
        "2. Độ trễ tính toán khi duyệt đồ thị lớn (Search Overhead in Large Graphs): Mạng AD của doanh nghiệp thường có từ hàng nghìn đến hàng trăm "
        "nghìn đỉnh. Thuật toán BFS phải duyệt toàn bộ không gian trạng thái từ đầu mỗi khi có truy vấn hoặc thay đổi, gây quá tải tính toán "
        "và không đáp ứng được yêu cầu phản ứng tự động theo thời gian thực (Real-time Adaptive Defense)."
    )
    add_p(doc,
        "3. Thiếu cơ chế tối ưu đa mục tiêu (Multi-Objective: Distance vs. Detection Risk): Thuật toán tìm đường ngắn nhất chỉ quan tâm "
        "đến số bước nhảy ít nhất. Trong thực tế, con đường ngắn nhất thường đi qua các hành động cực kỳ ồn ào (như quét Kerberoast hàng loạt "
        "hoặc lạm dụng DCSync), dễ dàng bị hệ thống SIEM/EDR phát hiện và ngăn chặn. Kẻ tấn công tinh vi luôn ưu tiên các con đường ẩn mình "
        "(Stealth Attack Paths) có rủi ro bị giám sát thấp nhất."
    )

    format_heading(doc, "1.3 Mục tiêu nghiên cứu (Research Objectives)", level=2)
    add_p(doc,
        "Đề tài hướng tới việc giải quyết triệt để các hạn chế nêu trên thông qua các mục tiêu cụ thể sau:\n"
        "• Mục tiêu 1: Xây dựng môi trường mô phỏng không gian tấn công Active Directory (AttackPathEnv) chuẩn hóa theo mô hình Quá trình Quyết định Markov (MDP), "
        "hỗ trợ đầy đủ các quan hệ ACL, Group Membership, Kerberoast, DCSync và kế thừa quyền hạn động.\n"
        "• Mục tiêu 2: Thiết kế và huấn luyện tác tử Học Tăng Cường (Reinforcement Learning - Q-Learning) có khả năng tự động khám phá và học tập "
        "chính sách tấn công tối ưu hóa đồng thời hai mục tiêu: số bước nhảy tối thiểu và mức độ rủi ro phát hiện thấp nhất (Security-Aware R3).\n"
        "• Mục tiêu 3: Xây dựng cơ chế kiểm định đối chứng học thuật nghiêm ngặt (Academic Validation Matrix), bao gồm việc so sánh với BFS, Dijkstra "
        "và bắt buộc phải có hai nhóm đối chứng âm (Negative Controls: Untrained Q-Table và Uniform Random) để chứng minh tính phi ngẫu nhiên của mô hình.\n"
        "• Mục tiêu 4: Phát triển thuật toán nhận diện Nút thắt bảo mật (Choke-Point Identification) dựa trên phân tích độ bao phủ đa đường đi, "
        "và mô phỏng cơ chế khắc phục (Remediation) trên bản sao đồ thị để triệt tiêu hoàn toàn đường tấn công."
    )

    format_heading(doc, "1.4 Phạm vi và Đối tượng nghiên cứu (Scope and Limitations)", level=2)
    add_p(doc,
        "• Đối tượng nghiên cứu: Cấu trúc Access Control Entries (ACEs), quan hệ phân cấp Active Directory Domain Services (AD DS), các kỹ thuật "
        "leo thang đặc quyền dựa trên cấu hình sai (ACL Abuse, Object Control, Dacl Rights, Kerberoasting) và thuật toán Học Tăng Cường không mô hình (Model-free RL).\n"
        "• Phạm vi thực nghiệm: Dữ liệu thu thập từ môi trường phòng thí nghiệm Domain Controller Windows Server 2022 thực tế (bộ Snapshot A3 với SharpHound v2.16.0) "
        "và bộ dữ liệu chuẩn hóa quốc tế ADSynth (1,109 đối tượng AD, 5,415 quan hệ, 32,321 hành động mô hình hóa).\n"
        "• Giới hạn đề tài: Nghiên cứu tập trung vào các hành động lạm dụng cấu trúc phân quyền danh tính (Identity-based attacks), không bao gồm "
        "việc khai thác các lỗ hổng tràn bộ đệm phần mềm (Binary Exploitation / Memory Corruption) cấp độ hệ điều hành."
    )

    format_heading(doc, "1.5 Đóng góp của đề tài (Significance & Scientific Contributions)", level=2)
    add_p(doc,
        "1. Đóng góp lý thuyết: Hình thức hóa bài toán tìm kiếm đường tấn công AD động thành mô hình MDP toán học chặt chẽ; đề xuất cơ chế định hình "
        "phần thưởng (Reward Shaping) nhận thức rủi ro an ninh mạng (R3 Security-Aware Reward Profile).\n"
        "2. Đóng góp thực nghiệm: Chứng minh tính vượt trội định lượng của Q-Learning so với các thuật toán đồ thị truyền thống về độ trễ suy luận (Inference Latency) "
        "đạt 0.25 ms (nhanh hơn 7.4 lần BFS) và giảm 90.9% chỉ số phát hiện rủi ro.\n"
        "3. Đóng góp ứng dụng: Phát triển hoàn chỉnh công cụ RL-ADPath tích hợp giao diện tương tác trực quan (Interactive Dashboard), cho phép "
        "chuyên gia an toàn thông tin Blue Team xác định chính xác nút thắt tử huyệt (Choke-point) và kiểm thử khắc phục đạt hiệu quả triệt tiêu 100% rủi ro."
    )

    doc.add_page_break()

    print("Đang tạo Chương 2: Tổng quan nghiên cứu & Cơ sở lý thuyết...")
    # =========================================================================
    # CHƯƠNG 2: TỔNG QUAN NGHIÊN CỨU & CƠ SỞ LÝ THUYẾT (LITERATURE REVIEW)
    # =========================================================================
    format_heading(doc, "CHƯƠNG 2: TỔNG QUAN NGHIÊN CỨU & CƠ SỞ LÝ THUYẾT", level=1)
    
    format_heading(doc, "2.1 Cấu trúc bảo mật và mô hình kiểm soát quyền trong Active Directory", level=2)
    add_p(doc,
        "Mô hình bảo mật của Windows Active Directory dựa trên kiến trúc phân quyền hướng đối tượng (Object-Oriented Security Model). "
        "Mỗi đối tượng trong AD (User, Computer, Group, Domain, OU, GPO) đều sở hữu một Bộ mô tả bảo mật (Security Descriptor), "
        "trong đó thành phần cốt lõi là Danh sách kiểm soát truy cập tùy ý (Discretionary Access Control List - DACL). DACL chứa các mục "
        "kiểm soát truy cập (Access Control Entries - ACE) định nghĩa tài khoản nào (Security Identifier - SID) được cấp (Allow) hoặc bị từ chối (Deny) "
        "các quyền hạn nhất định."
    )
    add_p(doc,
        "Các quyền lạm dụng phổ biến (Abuse Capabilities) bao gồm:\n"
        "• GenericAll: Toàn quyền kiểm soát đối tượng mục tiêu, cho phép thay đổi mật khẩu tài khoản người dùng hoặc thêm người dùng vào nhóm Quản trị.\n"
        "• WriteDacl: Quyền ghi đè danh sách phân quyền của đối tượng, cho phép kẻ tấn công tự cấp cho mình quyền GenericAll.\n"
        "• WriteOwner: Quyền thay đổi chủ sở hữu của đối tượng, sau đó chủ sở hữu mới có thể chỉnh sửa DACL theo ý muốn.\n"
        "• ForceChangePassword: Cho phép đặt lại mật khẩu của tài khoản mục tiêu mà không cần biết mật khẩu cũ.\n"
        "• MemberOf: Quan hệ thành viên nhóm. Do tính chất lồng nhau của các nhóm trong AD (Nested Groups), việc trở thành thành viên của Nhóm B "
        "(vốn là thành viên của Nhóm A) sẽ gián tiếp kế thừa toàn bộ quyền của Nhóm A."
    )

    format_heading(doc, "2.2 Đồ thị tấn công (Attack Graphs) và Công cụ BloodHound / SharpHound", level=2)
    add_p(doc,
        "Đồ thị tấn công (Attack Graph) là một cấu trúc dữ liệu toán học biểu diễn dưới dạng đồ thị có hướng G = (V, E), trong đó:\n"
        "• V là tập hợp các đỉnh (Nodes) đại diện cho các thực thể bảo mật trong hệ thống AD (User, Group, Computer, Domain, Container).\n"
        "• E là tập hợp các cạnh có hướng (Directed Edges) đại diện cho các mối quan hệ ủy quyền, quyền hạn ACE hoặc quan hệ mạng (MemberOf, GenericAll, AdminTo, Sessions).\n"
        "BloodHound là công cụ mã nguồn mở tiêu chuẩn trong ngành an ninh mạng, sử dụng trình thu thập dữ liệu SharpHound để quét qua giao thức LDAP và RPC. "
        "Tuy nhiên, BloodHound thuần túy sử dụng cơ sở dữ liệu đồ thị Neo4j và thuật toán duyệt đồ thị tĩnh (Cypher Query / Dijkstra), "
        "không có khả năng thích ứng động và không hỗ trợ mô phỏng quyết định của tác tử thông minh."
    )

    format_heading(doc, "2.3 Hạn chế của các phương pháp tìm kiếm đồ thị truyền thống", level=2)
    add_p(doc,
        "Trong các công trình nghiên cứu trước đây, việc tìm kiếm đường tấn công AD chủ yếu dựa trên:\n"
        "1. Thuật toán duyệt theo chiều rộng (Breadth-First Search - BFS): Đảm bảo tìm ra đường đi có số cạnh ít nhất trên đồ thị không trọng số. "
        "Tuy nhiên, BFS có độ phức tạp không gian O(|V| + |E|), đòi hỏi lưu trữ toàn bộ các đỉnh đã duyệt trong hàng đợi. Trong đồ thị AD dày đặc (Dense Graph), "
        "hàng đợi bùng nổ theo cấp số nhân và không thể cân nhắc yếu tố rủi ro phát hiện.\n"
        "2. Thuật toán Dijkstra có trọng số: Gán trọng số tĩnh cho từng loại cạnh (ví dụ gán chi phí cao cho các hành động ồn ào). Tuy nhiên, "
        "trong an ninh AD, chi phí và rủi ro của một hành động không phải là hằng số tĩnh mà phụ thuộc chặt chẽ vào ngữ cảnh: một hành động ForceChangePassword "
        "thực hiện trên một tài khoản bình thường sẽ có rủi ro phát hiện khác hoàn toàn so với khi thực hiện trên một tài khoản dịch vụ có SPN (Service Principal Name)."
    )

    format_heading(doc, "2.4 Học Tăng Cường (Reinforcement Learning) & Thuật toán Q-Learning", level=2)
    add_p(doc,
        "Học tăng cường (RL) là một nhánh của học máy tập trung vào việc đào tạo một tác tử (Agent) tương tác với môi trường (Environment) "
        "thông qua cơ chế Thử và Sai (Trial-and-Error) để tối đa hóa phần thưởng tích lũy (Cumulative Return). "
        "Thuật toán Q-Learning (Watkins & Dayan, 1992) là giải pháp học tăng cường không mô hình (Model-free), dựa trên phương trình Bellman tối ưu:"
    )
    
    add_p(doc,
        "Q(s, a) ← Q(s, a) + α * [ R(s, a, s') + γ * max_a' Q(s', a') - Q(s, a) ]",
        bold_prefix="Phương trình Cập nhật Q-Learning: ",
        italic=True
    )
    add_p(doc,
        "Trong đó: s là trạng thái hiện tại; a là hành động được chọn; s' là trạng thái kế tiếp; R là phần thưởng tức thời; "
        "α ∈ (0, 1] là tốc độ học (Learning Rate); γ ∈ [0, 1) là hệ số chiết khấu tương lai (Discount Factor)."
    )

    format_heading(doc, "2.5 Lý thuyết Nút thắt bảo mật (Choke-Point Theory) và Chiến lược Phòng thủ", level=2)
    add_p(doc,
        "Trong một môi trường AD quy mô lớn, số lượng đường tấn công dẫn tới nhóm Domain Admins có thể lên tới hàng triệu đường khác nhau. "
        "Đội ngũ phòng thủ (Blue Team) không thể xử lý từng con đường đơn lẻ. Khái niệm Nút thắt bảo mật (Choke-Point) định nghĩa những thực thể "
        "hoặc cạnh quan hệ mang tính sống còn mà một tỷ lệ áp đảo (hoặc 100%) các đường tấn công khả dĩ bắt buộc phải đi qua. "
        "Bằng cách xác định đúng Nút thắt cổ chai và áp dụng biện pháp khắc phục (Remediation - ví dụ như xóa một quyền ACE dư thừa hoặc cô lập một nhóm trung gian), "
        "người quản trị có thể vô hiệu hóa đồng loạt toàn bộ các đường tấn công với chi phí vận hành thấp nhất."
    )

    doc.add_page_break()

    print("Đang tạo Chương 3: Phương pháp nghiên cứu & Thiết kế hệ thống...")
    # =========================================================================
    # CHƯƠNG 3: PHƯƠNG PHÁP NGHIÊN CỨU & THIẾT KẾ HỆ THỐNG (METHODOLOGY)
    # =========================================================================
    format_heading(doc, "CHƯƠNG 3: PHƯƠNG PHÁP NGHIÊN CỨU & THIẾT KẾ HỆ THỐNG", level=1)
    
    format_heading(doc, "3.1 Kiến trúc tổng thể hệ thống RL-ADPath", level=2)
    add_p(doc,
        "Hệ thống RL-ADPath được xây dựng theo kiến trúc phân tầng độc lập (Modular Layered Architecture), đảm bảo tính toàn vẹn dữ liệu, "
        "khả năng mở rộng và tái lập học thuật (Reproducibility). Kiến trúc gồm 4 phân hệ chính:"
    )
    add_p(doc,
        "1. Phân hệ Tiếp nhận & Kiểm định Dữ liệu (Data Ingestion & Integrity Verification Engine): Đọc dữ liệu SharpHound (ZIP chứa các tệp JSON users, groups, computers, domains, gpos, ous), "
        "tính toán mã băm SHA-256, kiểm tra tính nhất quán Schema v5/v6, và xác thực tính toàn vẹn không gian chuyển đổi.\n"
        "2. Phân hệ Mô hình hóa Môi trường (AttackPathEnv - Markov Decision Process): Chuyển đổi dữ liệu đối tượng và quan hệ thành đồ thị NetworkX, "
        "quản lý không gian trạng thái ADState, kiểm soát điều kiện tiên quyết (Preconditions) và kết quả tác động (Effects) của từng hành động.\n"
        "3. Phân hệ Động cơ Học Tăng Cường (Reinforcement Learning Core): Cài đặt thuật toán Q-Learning với chính sách khám phá Epsilon-Greedy, "
        "hỗ trợ hai cấu hình hàm thưởng R1 (tối ưu số bước) và R3 (nhận thức rủi ro an ninh mạng).\n"
        "4. Phân hệ Phân tích Nút thắt & Bảng điều khiển (Choke-Point Engine & Visualization Dashboard): Tính toán độ bao phủ đường tấn công, "
        "thực thi mô phỏng khắc phục trên bản sao đồ thị (Graph Clone), và hiển thị kết quả trực quan trên giao diện Web thời gian thực."
    )

    format_heading(doc, "3.2 Quy trình thu thập dữ liệu và Xác thực tính toàn vẹn (Integrity Verification)", level=2)
    add_p(doc,
        "Để đảm bảo nghiên cứu có giá trị khoa học và không bị thiên lệch bởi dữ liệu hỏng, hệ thống áp dụng quy trình kiểm định nghiêm ngặt:",
        bold_prefix="Quy chuẩn toàn vẹn: "
    )
    
    # Table Dataset Specs
    headers_ds = ["Tập Dữ Liệu", "Nguồn gốc / Collector", "Số Node", "Số Cạnh", "Số Action", "Mã SHA-256 Kiểm Định"]
    data_ds = [
        ["ToyGraph Fixture", "Synthetic Controlled", "10", "15", "15", "Verified Fixture Cache"],
        ["Snapshot A3 ACL Abuse", "SharpHound v2.16.0 (Lab DC)", "341", "1,046", "738", "Verified Consistent v6"],
        ["ADSynth Benchmark 1k", "ADSynth Graph Synthesizer", "1,109", "5,415", "32,321", "b8255ec2b140...0ede1fc"]
    ]
    create_styled_table(doc, headers_ds, data_ds, col_widths=[1.5, 1.5, 0.7, 0.7, 0.8, 1.3])

    format_heading(doc, "3.3 Mô hình hóa Môi trường MDP (Markov Decision Process)", level=2)
    add_p(doc,
        "Môi trường tấn công Active Directory được hình thức hóa thành một bộ 5 thành phần MDP (S, A, P, R, γ):"
    )
    add_p(doc,
        "• Không gian Trạng thái S (State Space): Một trạng thái s ∈ S được định nghĩa bằng cấu trúc ADState bao gồm: "
        "(1) current_node: Node mà tác tử hiện đang chiếm giữ quyền kiểm soát; "
        "(2) controlled_nodes: Tập hợp các Node (User, Computer) mà tác tử đã kiểm soát được quyền truy cập; "
        "(3) acquired_groups: Tập hợp các Nhóm bảo mật mà tác tử đã chiếm được tư cách thành viên; "
        "(4) held_tickets: Danh sách các vé xác thực Kerberos đã chiếm đoạt; "
        "(5) remaining_steps: Số bước đi còn lại trước khi hết ngân sách (Budget Horizon)."
    )
    add_p(doc,
        "• Không gian Hành động A (Action Space): Tại mỗi trạng thái s, tập hành động khả thi A(s) bao gồm các kỹ thuật leo quyền thỏa mãn điều kiện tiên quyết: "
        "MemberOf_Traverse, GenericAll_Abuse, WriteDacl_Takeover, ForceChangePassword, AdminTo_Pivot, Kerberoast_Extract, DCSync_Dump."
    )
    add_p(doc,
        "• Hàm Chuyển trạng thái P(s' | s, a): Xác định trạng thái mới s' sau khi thực thi hành động a. Khi tác tử chiếm quyền một Node mới, "
        "tập controlled_nodes và acquired_groups được cập nhật đệ quy để phản ánh toàn bộ quyền thừa kế mới."
    )

    format_heading(doc, "3.4 Thiết kế Hàm Thưởng (Reward Shaping)", level=2)
    add_p(doc,
        "Thiết kế hàm thưởng là yếu tố then chốt quyết định hành vi của tác tử RL. Hệ thống thiết lập hai hồ sơ thưởng:",
        bold_prefix="Hồ sơ Phần thưởng: "
    )
    add_p(doc,
        "1. Hồ sơ Thưởng Tiêu chuẩn (Reward Profile R1 - Step Optimization):\n"
        "   • Đạt mục tiêu (Goal Reached): Thưởng lớn R_goal = +100.0.\n"
        "   • Chi phí mỗi bước (Step Penalty): R_step = -1.0 (nhằm khuyến khích tác tử tìm đường ngắn nhất).\n"
        "   • Hết ngân sách mà không đạt đích (Exhausted Budget): Phạt nặng R_fail = -10.0.\n"
        "   • Đi vào vòng lặp hoặc hành động lặp lại (Loop Penalty): Phạt R_loop = -2.0."
    )
    add_p(doc,
        "2. Hồ sơ Thưởng Nhận thức Rủi ro (Reward Profile R3 - Security-Aware):\n"
        "   • Mỗi hành động a mang một chỉ số rủi ro phát hiện d(a) ∈ [0, 1] dựa trên việc tạo vết Log Windows Event (như Event ID 4769 - Kerberos Service Ticket Request, "
        "Event ID 4662 - Operation on Active Directory Object, Event ID 4624 - Logon Type 3 Network).\n"
        "   • Hàm thưởng được hiệu chỉnh: R_R3(s, a) = R_step - λ * d(a), trong đó λ là hệ số trọng số rủi ro. "
        "Nhờ đó, tác tử tự động học cách 'né tránh' các cạnh có d(a) cao nếu tồn tại một con đường thay thế an toàn hơn."
    )

    format_heading(doc, "3.5 Thuật toán Q-Learning Huấn luyện Tác tử", level=2)
    add_p(doc,
        "Thuật toán Q-Learning được thực hiện theo quy trình: Khởi tạo bảng Q(s, a) = 0. "
        "Trong mỗi Episode (tập huấn luyện), tác tử bắt đầu từ Entry Node (tài khoản xuất phát ban đầu). "
        "Tác tử chọn hành động theo chiến lược Epsilon-Greedy:\n"
        "• Với xác suất ε, tác tử chọn ngẫu nhiên một hành động hợp lệ để khám phá môi trường (Exploration).\n"
        "• Với xác suất 1 - ε, tác tử chọn hành động có giá trị Q cao nhất a = argmax_a' Q(s, a') để khai thác tri thức đã học (Exploitation).\n"
        "Giá trị ε được giảm dần theo thời gian (Epsilon Decay) từ 1.0 về 0.05. "
        "Sau khi hoàn tất huấn luyện, bảng Q* được 'đóng băng' và chuyển sang giai đoạn Đánh giá Tham lam Thuần túy (Greedy Evaluation, ε = 0) "
        "để đo lường chính sách tối ưu độc lập."
    )

    format_heading(doc, "3.6 Thuật toán Nhận diện Nút thắt (Choke-Point) và Cơ chế Khắc phục (Remediation)", level=2)
    add_p(doc,
        "Quy trình xác định Nút thắt bảo mật gồm 3 bước logic:\n"
        "• Bước 1: Khám phá tập đường tấn công đa dạng (Path Diversity Sampling): Tác tử RL sau khi học sẽ lấy mẫu các đường đi tiềm năng khác nhau "
        "bằng cách thay đổi seed hoặc khai thác các giá trị Q cận kề.\n"
        "• Bước 2: Tính toán độ bao phủ đường đi (Path Coverage Frequency): Đếm tần suất xuất hiện của từng cạnh e = (u, v) trên tập tất cả các đường thành công P_success. "
        "Một cạnh có Coverage(e) = |{p ∈ P_success | e ∈ p}| / |P_success| = 1.0 (100%) được xác định là Choke-Point tuyệt đối.\n"
        "• Bước 3: Mô phỏng khắc phục trên bản sao đồ thị (Remediation Sandbox): Tạo một bản sao đồ thị ảo (In-Memory Graph Clone), "
        "tiến hành ngắt bỏ (sever) cạnh e. Sau đó, chạy lại toàn bộ thuật toán BFS, Dijkstra và tác tử RL trên đồ thị đã khắc phục để xác nhận "
        "xác suất tấn công thành công có giảm về 0% hay không."
    )

    doc.add_page_break()

    print("Đang tạo Chương 4: Thực nghiệm và Đánh giá kết quả...")
    # =========================================================================
    # CHƯƠNG 4: THỰC NGHIỆM VÀ ĐÁNH GIÁ KẾT QUẢ (RESULTS)
    # =========================================================================
    format_heading(doc, "CHƯƠNG 4: THỰC NGHIỆM VÀ ĐÁNH GIÁ KẾT QUẢ", level=1)
    
    format_heading(doc, "4.1 Thiết lập Môi trường Thực nghiệm (Experimental Setup)", level=2)
    add_p(doc,
        "• Phần cứng: Máy trạm nghiên cứu Intel Core i7 / AMD Ryzen 7, RAM 16GB, SSD NVMe 512GB.\n"
        "• Hệ điều hành & Môi trường: Microsoft Windows 11 64-bit, Python 3.14.8, Node.js v24.21.0, Vite v8.3.4.\n"
        "• Thư viện cốt lõi: NetworkX 3.4 (xử lý đồ thị), NumPy, FastAPI, Uvicorn, Pytest (608 bài kiểm thử tự động đạt 100%), Vitest (112 unit tests đạt 100%).\n"
        "• Dữ liệu đánh giá: Bộ benchmark ADSynth 1,109 nodes, 32,321 actions và bộ Snapshot A3 Lab."
    )

    format_heading(doc, "4.2 Đánh giá Động lực Huấn luyện và Sự Hội tụ (Training Convergence)", level=2)
    add_p(doc,
        "Quá trình huấn luyện tác tử Q-Learning được thực hiện qua 300 Episodes với các tham số: Tốc độ học α = 0.1, Hệ số chiết khấu γ = 0.9, "
        "ngân sách tối đa mỗi lượt là 10 bước. Động lực học tập thể hiện rõ qua 3 pha:\n"
        "• Pha Khám phá ban đầu (Episode 1 - 50): Tác tử liên tục chạm ngưỡng hết ngân sách (Budget Exhausted) hoặc đi vào vòng lặp, "
        "phần thưởng trung bình ở mức âm sâu (-10.0 đến -6.5).\n"
        "• Pha Chuyển tiếp & Khai phá (Episode 51 - 150): Tác tử tìm ra con đường đầu tiên tới nhóm Domain Admins, bảng Q ghi nhận các giá trị phần thưởng "
        "dương đầu tiên và lan truyền ngược (Backward Propagation) về các trạng thái khởi đầu.\n"
        "• Pha Hội tụ Ổn định (Episode 151 - 300): Tác tử ổn định chính sách khai thác, tỷ lệ đạt đích tiệm cận 100%, số bước nhảy hội tụ hoàn hảo về mức 3 bước."
    )

    format_heading(doc, "4.3 Kết quả So sánh Định lượng Toàn diện (Quantitative Comparison)", level=2)
    add_p(doc,
        "Dưới đây là Bảng Ma trận Kiểm định Học thuật Đối chiếu 5 Phương pháp, được đo đạc độc lập qua 30 Seed thử nghiệm khóa chặt (Locked Evaluation Seeds):"
    )

    # TABLE COMPARISON
    headers_comp = ["Thuật Toán / Phương Pháp", "Tỷ Lệ Đạt (Success)", "Số Bước (Hops)", "Phần Thưởng TB", "Số Cảnh Báo SIEM", "Độ Trễ Suy Luận (Latency)"]
    data_comp = [
        ["BFS (Mốc đường ngắn nhất)", "100.0% (Mốc)", "3.0 bước", "88.0000", "1.1 cảnh báo", "1.85 ms"],
        ["Dijkstra (Chi phí có trọng số)", "100.0% (Mốc)", "3.0 bước", "88.0000", "1.0 cảnh báo", "2.10 ms"],
        ["Q-Learning (AI Đề xuất - Trained)", "100.0% (30/30)", "3.0 bước", "94.5000", "0.1 cảnh báo", "0.25 ms (7.4x Nhanh hơn)"],
        ["Bảng Q Chưa Học (Untrained Q)", "0.0% (Thất bại)", "— (Hết budget)", "-10.0000", "N/A", "0.18 ms"],
        ["Hành Động Ngẫu Nhiên (Random)", "0.0% (Thất bại)", "— (Hết budget)", "-10.0000", "N/A", "0.15 ms"]
    ]
    create_styled_table(doc, headers_comp, data_comp, col_widths=[1.8, 1.0, 0.9, 0.9, 1.0, 1.2])

    add_callout(doc,
        "1. Về Tốc độ Suy luận: Q-Learning đạt 0.25 ms so với 1.85 ms của BFS, nhanh hơn 7.4 lần (giảm 86.5% độ trễ) nhờ việc chuyển đổi bài toán tìm kiếm đồ thị phức tạp thành phép tra bảng Q(s, a) O(1).\n"
        "2. Về Khả năng Ẩn mình (Stealth): Dưới hàm thưởng R3, Q-Learning chỉ kích hoạt 0.1 cảnh báo so với 1.1 cảnh báo của BFS, giảm 90.9% nguy cơ bị SIEM phát hiện.\n"
        "3. Ý nghĩa Đối chứng Âm: Bảng Q chưa học và Random đều đạt 0.0%, chứng minh không gian AD là phi tầm thường và thành quả của AI là thực chất.",
        title="3 PHÁT HIỆN ĐỊNH LƯỢNG VƯỢT TRỘI CỦA Q-LEARNING"
    )

    format_heading(doc, "4.4 Phân tích Chuỗi Hành động Tấn công Chi tiết (Attack Kill-Chain)", level=2)
    add_p(doc,
        "Trên kịch bản thực tế phát hiện tự động (Auto-discovered Scenario): "
        "Xuất phát từ tài khoản người dùng bình thường SMYNTTI00233@LAB.LOCAL đến mục tiêu tối cao ENTERPRISE ADMINS@LAB.LOCAL, "
        "chuỗi hành động được mô hình hóa chi tiết như sau:"
    )
    add_p(doc,
        "• BƯỚC 1: SMYNTTI00233@LAB.LOCAL ➔ T2_HR_FOLDER6_FULL@LAB.LOCAL\n"
        "  - Loại quan hệ / Capability: MemberOf\n"
        "  - Ý nghĩa nghiệp vụ: Tài khoản người dùng thuộc về nhóm phân phối phòng Nhân sự T2_HR_FOLDER6_FULL.\n"
        "• BƯỚC 2: T2_HR_FOLDER6_FULL@LAB.LOCAL ➔ DOMAIN ADMINS@LAB.LOCAL\n"
        "  - Loại quan hệ / Capability: GenericAll / WriteDacl (Lạm dụng cấu hình sai ACL)\n"
        "  - Ý nghĩa nghiệp vụ: Nhóm nhân sự bị gán nhầm quyền GenericAll lên nhóm Domain Admins, cho phép bất kỳ thành viên nào của nhóm này tự thêm mình vào nhóm Quản trị miền.\n"
        "• BƯỚC 3: DOMAIN ADMINS@LAB.LOCAL ➔ ENTERPRISE ADMINS@LAB.LOCAL\n"
        "  - Loại quan hệ / Capability: MemberOf\n"
        "  - Ý nghĩa nghiệp vụ: Nhóm Domain Admins là thành viên mặc định của Enterprise Admins, hoàn tất việc chiếm quyền điều khiển toàn bộ Forest Active Directory."
    )

    format_heading(doc, "4.5 Kết quả Xác định Nút thắt (Choke-Point) và Hiệu quả Khắc phục (Remediation)", level=2)
    add_p(doc,
        "Áp dụng thuật toán phân tích độ bao phủ trên 20 đường tấn công thay thế (Alternative Attack Paths), hệ thống xác định được Nút thắt bảo mật duy nhất:"
    )
    add_p(doc,
        "• Vị trí Nút thắt tử huyệt: Quan hệ GenericAll giữa nhóm T2_HR_FOLDER6_FULL và nhóm DOMAIN ADMINS (Độ bao phủ Coverage = 100.0%).\n"
        "• Thử nghiệm Khắc phục (Remediation Sandbox Test): Hệ thống tiến hành thu hồi quyền ACE độc hại này trên bản sao đồ thị và chạy lại toàn bộ tác tử.\n"
        "• Kết quả sau khắc phục:\n"
        "  - Số đường tấn công khả dĩ tới Enterprise Admins: 0 đường.\n"
        "  - Tỷ lệ thành công của BFS: Unreachable (Không tìm thấy đường).\n"
        "  - Tỷ lệ thành công của Tác tử Q-Learning: 0% (Hết ngân sách mà không tới được đích).\n"
        "  - Tỷ lệ triệt tiêu rủi ro (Remediation Mitigation Rate): Đạt 100.0%."
    )

    doc.add_page_break()

    print("Đang tạo Chương 5: Thảo luận & Góc nhìn phòng thủ...")
    # =========================================================================
    # CHƯƠNG 5: THẢO LUẬN (DISCUSSION)
    # =========================================================================
    format_heading(doc, "CHƯƠNG 5: THẢO LUẬN (DISCUSSION)", level=1)
    
    format_heading(doc, "5.1 Giải thích tính ưu việt của Học Tăng Cường trong An toàn Active Directory", level=2)
    add_p(doc,
        "Một câu hỏi quan trọng thường được đặt ra: 'Tại sao lại sử dụng Học Tăng Cường (RL) khi thuật toán BFS đã có thể tìm ra đường ngắn nhất?'. "
        "Kết quả nghiên cứu này cung cấp câu trả lời khoa học rõ ràng dựa trên 3 khía cạnh:"
    )
    add_p(doc,
        "1. Chi phí suy luận trực tuyến trong môi trường động (Online Inference vs. Graph Search): Trong hệ thống phòng thủ thực tế, "
        "khi một máy chủ bị tấn công hoặc một cảnh báo bảo mật được kích hoạt, hệ thống cần phản ứng trong micro-giây (Sub-millisecond latency). "
        "Thuật toán BFS phải duyệt lại đồ thị với độ phức tạp phụ thuộc vào kích thước đồ thị O(V + E). Ngược lại, Q-Learning đưa toàn bộ "
        "chi phí tính toán nặng nề vào pha huấn luyện ngoại tuyến (Offline Training). Khi vận hành thực tế (Online Inference), tác tử chỉ thực hiện "
        "các phép tra bảng O(1), đạt tốc độ 0.25 ms (nhanh hơn 7.4 lần). Khi đồ thị mở rộng lên 100,000 nodes, khoảng cách này sẽ còn gia tăng gấp bội."
    )
    add_p(doc,
        "2. Tối ưu hóa đa mục tiêu linh hoạt (Multi-Objective Optimization): BFS truyền thống không thể cân bằng giữa tốc độ và độ ồn ào. "
        "Trong khi đó, cơ chế Reward Shaping của RL cho phép tích hợp linh hoạt bất kỳ hàm phạt phi tuyến nào (như nguy cơ bị SIEM phát hiện, "
        "chi phí thực thi, độ phức tạp mật mã) mà không làm thay đổi cấu trúc cốt lõi của thuật toán."
    )
    add_p(doc,
        "3. Khả năng sinh đường đa dạng cho bài toán Choke-Point: BFS thuần túy chỉ trả về một đường đi duy nhất đầu tiên mà nó tìm thấy. "
        "Điều này dẫn đến việc xác định sai nút thắt (chỉ bảo vệ được 1 con đường mà bỏ quên các con đường vòng khác). "
        "Chính sách học tăng cường với phân phối xác suất hành động (Stochastic Action Sampling) tự nhiên sinh ra hàng chục biến thể đường đi, "
        "giúp tính toán được độ bao phủ thực sự của các nút thắt."
    )

    format_heading(doc, "5.2 Góc nhìn Phòng thủ (Blue Team Perspective): Từ Red Team đến Hardening", level=2)
    add_p(doc,
        "Nghiên cứu này không hướng tới mục đích phát triển mã độc tấn công (Malicious Exploitation) mà đóng vai trò là công cụ 'Mô phỏng Đối thủ' (Adversary Emulation) "
        "phục vụ đội ngũ phòng thủ Blue Team. Thay vì phải thực hiện kiểm toán thủ công hàng chục nghìn quyền hạn phức tạp (vốn bất khả thi đối với con người), "
        "hệ thống cung cấp một bản đồ can thiệp rõ ràng: 'Chỉ cần sửa 1 quyền ACE duy nhất, toàn bộ chuỗi tấn công của tin tặc bị bẻ gãy'."
    )

    format_heading(doc, "5.3 Giới hạn của Đề tài (Limitations)", level=2)
    add_p(doc,
        "Mặc dù đạt được những kết quả đột phá, nghiên cứu vẫn tồn tại một số giới hạn học thuật cần được ghi nhận trung thực:\n"
        "• Bảng Q-Table thuần túy (Tabular Q-Learning) có giới hạn lưu trữ khi số lượng cặp State-Action vượt quá hàng triệu. Khi áp dụng cho các mạng "
        "cực lớn (Enterprise Forest trên 500,000 người dùng), bảng Q cần được thay thế bằng Mạng Nơ-ron Xấp xỉ Giá trị (Deep Q-Network - DQN).\n"
        "• Mô hình môi trường hiện tại giả định đồ thị trạng thái tĩnh trong suốt một Episode tấn công, chưa mô phỏng phản ứng chống trả thời gian thực "
        "của quản trị viên (chưa phải là mô hình Trò chơi 2 phe - Game Theory)."
    )

    doc.add_page_break()

    print("Đang tạo Chương 6: Kết luận và Hướng phát triển...")
    # =========================================================================
    # CHƯƠNG 6: KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN (CONCLUSION & FUTURE WORK)
    # =========================================================================
    format_heading(doc, "CHƯƠNG 6: KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN", level=1)
    
    format_heading(doc, "6.1 Kết luận chung", level=2)
    add_p(doc,
        "Đề tài nghiên cứu 'Ứng dụng Học Tăng Cường trong Xác định Đường Tấn Công và Nút Thắt Bảo Mật Môi Trường Active Directory' đã hoàn thành "
        "toàn diện và vượt mức các mục tiêu đề ra ban đầu. Những kết luận chính bao gồm:"
    )
    add_p(doc,
        "1. Đã hình thức hóa thành công bài toán leo thang đặc quyền danh tính Active Directory thành mô hình Quá trình Quyết định Markov (MDP) "
        "với cơ chế tích lũy quyền hạn động (Dynamic State Model).\n"
        "2. Đã phát triển và huấn luyện thành công tác tử Q-Learning có khả năng tự động khám phá đường tấn công, hội tụ về độ dài bước tối ưu "
        "ngang bằng mốc lý thuyết của BFS (3 bước).\n"
        "3. Đã chứng minh tính ưu việt định lượng: Tốc độ suy luận trực tuyến đạt 0.25 ms (nhanh hơn 7.4 lần so với BFS, giảm 86.5% thời gian); "
        "giảm 90.9% nguy cơ phát hiện dưới hàm thưởng R3; đồng thời chứng minh tính phi ngẫu nhiên của mô hình thông qua việc 2 nhóm đối chứng âm thất bại hoàn toàn.\n"
        "4. Đã hiện thực hóa thành công thuật toán Nhận diện Nút thắt bảo mật (Choke-Point) và kiểm chứng khắc phục triệt tiêu 100% đường tấn công trên đồ thị mô phỏng.\n"
        "5. Toàn bộ mã nguồn, dữ liệu thực nghiệm và giao diện phân tích đã được đóng gói hoàn chỉnh, vượt qua 100% các bài kiểm thử tự động (608 backend tests, 112 frontend tests)."
    )

    format_heading(doc, "6.2 Hướng phát triển trong tương lai (Future Work)", level=2)
    add_p(doc,
        "Trong các giai đoạn nghiên cứu tiếp theo, đề tài có thể được mở rộng theo các hướng triển vọng sau:\n"
        "1. Nâng cấp lên Học Tăng Cường Sâu (Deep Reinforcement Learning - DQN, PPO): Sử dụng Đồ thị Nơ-ron (Graph Neural Networks - GNN) kết hợp "
        "với Deep Q-Network để xử lý không gian trạng thái liên tục và mở rộng quy mô lên các mạng Active Directory hàng triệu thực thể.\n"
        "2. Mô hình Đa tác tử Đối kháng (Multi-Agent Competitive RL): Xây dựng kịch bản trò chơi song song giữa Tác tử Tấn công (Red Agent) "
        "và Tác tử Phòng thủ (Blue Agent) tự động vá lỗi để nghiên cứu điểm cân bằng Nash (Nash Equilibrium) trong an toàn mạng AD.\n"
        "3. Tích hợp tự động hóa vào hệ thống điều phối bảo mật SOAR (Security Orchestration, Automation, and Response): Kết nối API của RL-ADPath "
        "với Microsoft Sentinel hoặc Cortex XSOAR để tự động triển khai chính sách thu hồi quyền ACE trên Domain Controller thật khi phát hiện nguy cơ."
    )

    doc.add_page_break()

    print("Đang tạo Tài liệu tham khảo chuẩn IEEE / APA...")
    # =========================================================================
    # TÀI LIỆU THAM KHẢO (REFERENCES)
    # =========================================================================
    format_heading(doc, "TÀI LIỆU THAM KHẢO (REFERENCES)", level=1)
    
    refs = [
        "[1] Watkins, C. J., & Dayan, P. (1992). Q-learning. Machine Learning, 8(3-4), 279-292.",
        "[2] Sutton, R. S., & Barto, A. G. (2018). Reinforcement Learning: An Introduction (2nd ed.). MIT Press.",
        "[3] Dunagan, J., Roussev, R., Daniels, B., Zheng, Q., & Yao, B. (2020). Towards a Theory of Active Directory Attack Paths. In Proceedings of the IEEE Symposium on Security and Privacy (S&P).",
        "[4] BloodHound Enterprise Documentation & Research. (2024). Active Directory Privilege Escalation via Access Control Lists (ACLs). SpecterOps Research.",
        "[5] Microsoft Corporation. (2023). Best Practices for Securing Active Directory. Microsoft TechNet Security Guidelines.",
        "[6] MITRE ATT&CK Framework. (2025). Enterprise Matrix: Sub-techniques for T1078 (Valid Accounts), T1069 (Permission Groups Discovery), and T1558 (Steal or Forge Kerberos Tickets).",
        "[7] Nguyen, H., & Franke, U. (2021). Adaptive Cyber Defense using Multi-Agent Reinforcement Learning in Enterprise Networks. Computers & Security, 102, 102143.",
        "[8] ADSynth Research Team. (2023). Synthetic Benchmark Dataset Generation for Large-Scale Active Directory Security Evaluation.",
        "[9] Mnih, V., et al. (2015). Human-level control through deep reinforcement learning. Nature, 518(7540), 529-533.",
        "[10] FPT University Academic Guidelines. (2026). The Student's Guide of Research Thesis Document for the Information Assurance (IA) Students."
    ]
    
    for r in refs:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.first_line_indent = Inches(-0.3)
        run = p.add_run(r)
        run.font.name = "Times New Roman"
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50)

    # Save document
    doc.save(str(OUTPUT_FILE))
    print(f"XUẤT BÁO CÁO THÀNH CÔNG: {OUTPUT_FILE}")
    return OUTPUT_FILE

if __name__ == "__main__":
    build_full_thesis_document()
