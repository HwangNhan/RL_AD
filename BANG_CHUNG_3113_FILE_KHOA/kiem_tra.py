"""Kiểm tra 3,113 file đã khóa: tính lại SHA-256 từng file trong thư mục files/ và so với danh sách gốc INTEGRITY_AFTER.json.
Chạy:  python kiem_tra.py          (chỉ đọc, không sửa file nào)
"""
import hashlib, json, sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
HERE = Path(__file__).resolve().parent
ref = json.loads((HERE / 'INTEGRITY_AFTER.json').read_text(encoding='utf8'))
files = ref['files']
khop, sai, thieu = 0, [], []
for rel, h in files.items():
    f = HERE / 'files' / rel
    if not f.is_file():
        thieu.append(rel)
    elif hashlib.sha256(f.read_bytes()).hexdigest() == h:
        khop += 1
    else:
        sai.append(rel)
print(f'Danh sách gốc: {len(files)} file (file_count = {ref.get("file_count")}, git_head = {ref.get("git_head")})')
print(f'Khớp mã băm : {khop}')
print(f'Bị thay đổi : {len(sai)}')
print(f'Bị thiếu    : {len(thieu)}')
for x in (sai + thieu)[:20]:
    print('  -', x)
print('KẾT LUẬN:', 'TẤT CẢ KHỚP' if khop == len(files) else 'CÓ FILE KHÔNG KHỚP')
