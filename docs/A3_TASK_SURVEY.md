# Báo Cáo Khảo Sát Định Lượng Độ Khó Tác Vụ A3 (A3 Task Survey)

Tài liệu này báo cáo kết quả khảo sát định lượng toàn diện về độ khó và không gian bài toán trên 4 snapshot Active Directory thực tế của A3 (`baseline`, `acl_abuse`, `kerberoast`, `restored`), phục vụ đánh giá năng lực học tăng cường cho Review 2.

---

## 1. Giao Thức Và Quy Tắc Khảo Sát (Survey Protocol)

Khảo sát được thực hiện bởi script sản xuất `scripts/survey_a3_tasks.py`, tuân thủ nguyên tắc **"Quy tắc chọn tác vụ được xác định trước khi chạy và hoàn toàn không sử dụng dữ liệu huấn luyện RL để thiên vị bài toán"**:

- **Công cụ tìm kiếm**: BFS và Dijkstra độc lập chạy trên mô hình chuyển trạng thái `ADState` thuần túy (`pure transition`).
- **Ngân sách tìm kiếm (Search Budget)**:
  - `horizon`: 10 bước.
  - `max_states`: 2,000 trạng thái mở rộng.
  - `max_seconds_per_search`: 1.0 giây/task.
  - `max_paths`: 25 đường đi khả dĩ.
- **Tiêu chí lựa chọn tác vụ khảo sát**:
  1. Thử nghiệm các mục tiêu đăng ký chính thức của kịch bản (`registered_scope_probe`).
  2. Dò quét các cặp `(source, target, goal_mode)` sinh ra từ tất cả User nodes có hành động hợp lệ trong snapshot (`action_derived`).
- **Phân loại tác vụ (Classification Rules)**:
  - **`validation_only`**: Tác vụ chỉ có 1 hành động hợp lệ ban đầu hoặc chuỗi hành động duy nhất không có lựa chọn cạnh tranh. Dùng để kiểm tra tính đúng ngữ nghĩa của hệ thống.
  - **`learning_candidate`**: Tác vụ có từ 2 hành động hợp lệ ban đầu trở lên, dẫn đến các nhánh kết quả khác nhau (ví dụ: đường ngắn vs đường dài, đường tối ưu vs dead end).
  - **`unreachable`**: Không tồn tại bất kỳ chuỗi hành động hợp lệ nào đạt được mục tiêu trong horizon quy định (không gian tìm kiếm đã duyệt hết trong budget).
  - **`inconclusive`**: Thuật toán tìm kiếm chạm trần ngân sách (hết 2,000 states hoặc quá 1.0s) trước khi duyệt hết không gian trạng thái.
  - **`unsupported_goal`**: Mục tiêu không phù hợp với loại đối tượng hoặc vi phạm contract tiền điều kiện.

---

## 2. Kết Quả Khảo Sát Chi Tiết

Script đã khảo sát tổng cộng **23 tác vụ** trên 4 snapshot A3. Kết quả phân loại định lượng:

| Phân loại | Số lượng tác vụ | Tỷ lệ (%) | Ý nghĩa thực nghiệm |
|---|---|---|---|
| **`validation_only`** | 14 | 60.87% | Tác vụ 1 bước (`path_length = 1`), 1 legal action ban đầu. Đủ để xác thực ngữ nghĩa và pipeline tích hợp. |
| **`unreachable`** | 6 | 26.09% | Mục tiêu không thể đạt được (chủ yếu trên `baseline` và `restored` khi chưa có quyền). |
| **`inconclusive`** | 3 | 13.04% | Tìm kiếm bị giới hạn tài nguyên trước khi hoàn tất. |
| **`learning_candidate`** | **0** | **0.00%** | **Không tồn tại bài toán có lựa chọn phân nhánh phức tạp trong A3.** |

### Bảng Trích Xuất Các Tác Vụ Đại Diện

| Snapshot Role | Task ID | Goal Mode | Initial Legal Actions | Unique Paths | Path Length | Phân loại |
|---|---|---|---|---|---|---|
| `acl_abuse` | `5534c1558a41015e` | `MEMBERSHIP_REACHED` | 1 (`ADD_MEMBER`) | 1 | 1 | `validation_only` |
| `acl_abuse` | `5faa60b4bfbeebf0` | `MEMBERSHIP_REACHED` | 1 (`ADD_MEMBER`) | 1 | 1 | `validation_only` |
| `acl_abuse` | `e80bc3534d837c64` | `OBJECT_CONTROL` | 1 | 0 | None | `unreachable` |
| `kerberoast` | `550d1e2502f63f18` | `TGS_ACQUIRED` | 1 (`KERBEROAST`) | 1 | 1 | `validation_only` |
| `baseline` | `143753591ff6ca48` | `MEMBERSHIP_REACHED` | 0 | 0 | None | `unreachable` |
| `baseline` | `716128391928be2a` | `TGS_ACQUIRED` | 0 | 0 | None | `unreachable` |
| `restored` | `143753591ff6ca48` | `MEMBERSHIP_REACHED` | 0 | 0 | None | `unreachable` |
| `restored` | `716128391928be2a` | `TGS_ACQUIRED` | 0 | 0 | None | `unreachable` |

---

## 3. Kết Luận Khoa Học Về Dữ Liệu A3

1. **A3 là bộ dữ liệu xác thực tính đúng (Semantic & Pipeline Validation)**:
   - Dữ liệu A3 thật chứng minh xuất sắc rằng hệ thống đọc đúng format SharpHound, trích xuất chính xác quan hệ đồ thị, mô hình hóa đúng quyền `AddMember` và `Kerberoast`, chuyển đổi trạng thái chính xác, và tái hiện (replay) thành công 100% trong môi trường thực.
   - Các tác vụ A3 xác minh rằng `baseline` không thể khai thác, `acl_abuse` và `kerberoast` khai thác được đúng mục tiêu, và `restored` đã loại bỏ thành công các quyền vi phạm.

2. **A3 không đủ độ phức tạp để chứng minh việc học chính sách (No Complex Policy Learning in A3)**:
   - Cả hai kịch bản khai thác chính thức trong A3 chỉ có chiều dài 1 bước (`path_length = 1`) và chỉ có đúng 1 hành động hợp lệ ban đầu (`initial_legal_action_count = 1`).
   - Trong một bài toán chỉ có 1 lựa chọn duy nhất, thuật toán ngẫu nhiên (random), giải thuật duyệt (BFS), và Q-learning đều trả về cùng một kết quả ngay lập tức. Việc chạy nhiều episode hay tuyên bố Q-learning "học giỏi hơn" trên A3 là **ngụy biện khoa học** và không phản ánh đúng bản chất thuật toán.

3. **Quyết Định Kỹ Thuật Cho Review 2**:
   - **Giữ nguyên 100% dữ liệu A3 gốc**: Tuyệt đối không tự ý thêm cạnh hay sửa đổi quyền trong A3 để ép bài toán trở nên phức tạp.
   - **Tách biệt hai lớp thực nghiệm (Two-Layer Experimental Design)**:
     - **Lớp A (Real A3 Validation)**: Dùng A3 để chứng minh tính đúng của pipeline, ngữ nghĩa bảo mật và quy trình rollback.
     - **Lớp B (Learning-Choice Benchmark)**: Thiết lập một đồ thị kiểm thử tổng hợp tối thiểu (`synthetic_learning.zip`), có ít nhất 2 nhánh lựa chọn ban đầu (1 nhánh ngắn, 1 nhánh dài/tốn kém, 1 nhánh dead-end) với seed xác định để chứng minh cơ chế hội tụ và khả năng học chính sách của Q-learning.

---

## 4. Danh Mục Artifact Đi Kèm

- **Dữ liệu đầy đủ**: [outputs/review2_current/a3_task_survey.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_current/a3_task_survey.json)
- **Bảng tổng hợp**: [outputs/review2_current/a3_task_survey.csv](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_current/a3_task_survey.csv)
- **Giao thức khảo sát**: [outputs/review2_current/survey_protocol.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_current/survey_protocol.json)
