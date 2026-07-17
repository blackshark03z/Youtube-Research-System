# Stage 0 — Premise Gate

AUTHORITATIVE CONTENT

Stage 0 được thực hiện trước Prompt 1. Candidate không được tạo project hoặc vào research workflow nếu chưa PASS.

Hard Gate
PASS
FAIL
Cold-audience comprehension
Hiểu stakes trong một câu
Cần giải thích background
Concrete action/consequence
Có hành động hoặc hậu quả
Chỉ có abstract theme
One-image conflict
Tối đa hai thành phần chính
Collage/infographic
Specific information gap
Câu hỏi cụ thể
Common-sense answer
160 px readability
Đọc được trên mobile
Chi tiết nhỏ
First-15-second proof
Dựng được ngay
Cần context dài

Demand Anchor Rule
Mỗi candidate phải xác định demand-driving event, object hoặc action. Title hoặc thumbnail phải giữ anchor này. Nếu loại bỏ, package phải nêu rõ replacement anchor mạnh hơn. Không có replacement thuyết phục: HOLD/REJECT.

Required fields:
DEMAND ANCHOR
TITLE KEEPS ANCHOR: YES/NO
THUMBNAIL KEEPS ANCHOR: YES/NO
REPLACEMENT ANCHOR
WHY STRONGER

COLLECTOR TECHNICAL OUTPUT ADAPTER

- Output artifact: `premise_gate_contract.json`
- Response mode: single artifact
- `decision` uses `PASS`, `HOLD`, or `REJECT`
- `hook_evidence_status` uses `VERIFIED`, `ATTRIBUTED`, or `UNVERIFIED`
- JSON booleans stay JSON booleans
