"""Create report/v3_5_vi/build_v35_vi.py from report/v3_5/build_v35.py for the Vietnamese edition.
Changes: Markdown from report/v3_5_vi/md (HERE/'md'); base = the English v3.5 Final_Candidate .docx (read only; the v3.4 file is no
longer in report/); intermediate output *_VI_build.docx (then vi_postprocess_v35.py); crops read from report/figures_final/diagrams/png (byte-identical
files); the three panel captions in Vietnamese. Everything else (figures, Figure 19 = source PNG byte for byte, references, layout rules,
portrait sections) is unchanged."""
from pathlib import Path

HERE = Path(__file__).parent
s = (HERE.parent / 'v3_5/build_v35.py').read_text(encoding='utf8')
REPL = [
    ("SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_4_Final.docx'",
     "SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.docx'"),
    ("OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.docx'",
     "OUT = A1 / 'report/v3_5_vi/RL_ADPath_Capstone_Report_v3_5_VI_build.docx'"),
    ("A1 / 'report/figures_final/diagrams/png/arch_v4_crop_a.png', 'Enlarged original view of ingestion and dataset-wide task selection.'",
     "A1 / 'report/figures_final/diagrams/png/arch_v4_crop_a.png', 'Góc nhìn nguyên bản phóng to của giai đoạn tiếp nhận và chọn task trên toàn dataset.'"),
    ("A1 / 'report/figures_final/diagrams/png/arch_v4_crop_b.png', 'Enlarged original view of the finite-horizon MDP, T2 and comparison methods.'",
     "A1 / 'report/figures_final/diagrams/png/arch_v4_crop_b.png', 'Góc nhìn nguyên bản phóng to của MDP horizon hữu hạn, T2 và các phương pháp so sánh.'"),
    ("A1 / 'report/figures_final/diagrams/png/arch_v4_crop_c.png', 'Enlarged original view of policy hotspots, exact choke verification and result delivery.'",
     "A1 / 'report/figures_final/diagrams/png/arch_v4_crop_c.png', 'Góc nhìn nguyên bản phóng to của policy hotspot, xác minh nút thắt chính xác và bàn giao kết quả.'"),
]
for old, new in REPL:
    assert s.count(old) == 1, old
    s = s.replace(old, new)
assert "'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.docx'" in s and 'VI_build' in s
(HERE / 'build_v35_vi.py').write_text(s, encoding='utf8', newline='\n')
print('written build_v35_vi.py')
