# SW Analyzer

Công cụ phân tích tài khoản **Summoners War: Sky Arena** chạy hoàn toàn trong trình duyệt, đọc file JSON do [SWEX (Summoners War Exporter)](https://github.com/Xzandro/sw-exporter) xuất ra.

**Mở app:** https://trietle2018.github.io/vibe-coding/sw-analyzer/

## Tính năng
- **Tổng quan** tài khoản: monster, rune, efficiency, phân bố speed sub.
- **Monster & Speed**: speed RTA / PvE, tick, speed còn thiếu để lên tick kế tiếp.
- **Rune**: lọc, efficiency, gợi ý rune nên bán.
- **Grind / Gem**: gợi ý dựa trên đúng số đá trong kho.
- **Team RTA**: pick 5, con bị cấm, leader (tự đọc leader skill), thứ tự ra lượt; nhật ký trận + xuất JSON/CSV.
- **Build theo monster**: mục tiêu chỉ số RTA / Guild suy ra từ skill, team đi kèm từ các đội đã lưu.
- **Optimizer**: tối ưu rune theo set, main stat, min/max chỉ số, ghim build cho cả đội.

## Cách dùng
1. Xuất file JSON bằng SWEX (đăng nhập game khi SWEX đang chạy proxy).
2. (Khuyên dùng) Tải tên + dữ liệu skill monster một lần:
   ```
   python sw_tick.py --names
   ```
   Lệnh tạo file `sw_monster_data.json` (dữ liệu từ [SWARFARM](https://swarfarm.com)).
3. Mở app, bấm **Chọn file JSON**, chọn file tài khoản và `sw_monster_data.json`.

## Quyền riêng tư
File của bạn **không được gửi đi đâu**: mọi xử lý chạy trong trình duyệt. Nhật ký trận và cài đặt lưu trong bộ nhớ trình duyệt của bạn.

## Công cụ dòng lệnh `sw_tick.py`
```
python sw_tick.py -n Okeanos              # chỉ số + tick
python sw_tick.py --top 20                # 20 con nhanh nhất
python sw_tick.py -n Aragorn --opt --min spd=250 --max hp,def   # tối ưu rune
```

---
Công cụ cộng đồng không chính thức, không liên kết với Com2uS.
