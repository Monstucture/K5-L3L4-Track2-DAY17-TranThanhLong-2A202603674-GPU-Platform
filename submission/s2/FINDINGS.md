# S2 · Findings

Nguồn số liệu: [predictions.yaml](predictions.yaml) (commit `7bc9559`, trước matrix), [matrix.json](../../results/s2/matrix.json), [scale_w1_processes.json](../../results/s2/scale_w1_processes.json), [shard.json](../../results/s2/shard.json), [autoscale_cpu_sim.json](../../results/s2/autoscale_cpu_sim.json), [autoscale_queue_sim.json](../../results/s2/autoscale_queue_sim.json).

Máy đo: cpu count 24 - os: Windows 11 - python 3.12.10 · `n_workers` = 8

## 1. Dự đoán so với số đo

Speed-up = thời gian sequential ÷ thời gian của mode.

| Workload | Mode | Dự đoán | Đo được | Đúng/sai | Giải thích |
|---|---|---|---|---|---|
| W1 route cost | threads | 0.95 | 0.98 | Đúng | không biết nhưng số gần đúng  |
| W1 route cost | processes | 4.0 | 2.74 | Sai | tổng thời gian sequential chỉ có 1.23 s, nên phần overhead vài trăm ms chiếm một tỷ lệ rất lớn. |
| W1 route cost | async | 1.0 | 0.82 | Sai | phải trả thêm chi phí tạo coroutine/task và vòng lặp của event loop. Kết quả là chậm hơn |
| W2 checksum | threads | 5.0 | 8.17 | Sai | sequential chỉ chạy 0.77 s, nên vài chục ms nhiễu là đủ đẩy số lên |
| W2 checksum | processes | 3.5 | 2.05 | Sai | ở đây threads thắng vì chúng dùng chung bộ nhớ, không phải copy |
| W2 checksum | async | 1.0 | 0.98 | Đúng | Gần đúng nhưng chắc tại máy chạy |
| W3 remote call | threads | 7.5 | 7.75 | Đúng | ko chắc |
| W3 remote call | processes | 5.0 | 6.80 | Sai | cùng một overhead, nhưng tác động phụ thuộc vào tổng thời gian |
| W3 remote call | async | 7.8 | 7.67 | Đúng | |

Thời gian sequential: W1 1.23 s · W2 0.77 s · W3 6.76 s.

### Bài học chọn threads / processes / async

W1 thì process khi việc dài
w2 thì threads hashlib nhả GIL nên threads chạy song song thật
w3 thì async hoặc threads đều ok Phần lớn thời gian là chờ

## 2. Amdahl cho W1 processes

| n | Thời gian (s) | S(n) đo được | S(n) theo Amdahl với s đã fit |
|---|---|---|---|
| 1 | 1.747 | 1.00 | 1.00 |
| 2 | 1.066 | 1.64 | 1.63 |
| 4 | 0.735 | 2.38 | 2.37 |
| 8 | 0.574 | 3.04 | 3.07 |

Công thức: `S(n) = 1 / (s + (1 − s)/n)`

- Cách fit `s`: biến đổi công thức thành `1/S − 1/n = s·(1 − 1/n)`, tức là dạng tuyến tính y = s·x. Fit bình phương tối thiểu qua gốc với 3 điểm n = 2, 4, 8: `s = Σxy / Σx²`. Nếu tính riêng từng điểm bằng `s = (n/S − 1)/(n − 1)` thì được 0.220, 0.227, 0.233.
- `s` = 0.23
- Speed-up tối đa khi n → ∞ = `1/s` =  4.4x
- Phần không song song được gồm những gì: Khởi động process (Windows dùng `spawn`: mỗi process mở Python mới và import lại module), Pickle input gửi sang process con, rồi unpickle kết quả gửi về
- Nếu tăng số task hoặc độ dài mỗi task thì `s` thay đổi thế nào: Task dài hơn → `s` giảm, vì overhead khởi động là cố định còn phần tính toán song song tăng lên. Nhiều task nhỏ hơn → `s` tăng, vì mỗi task đều tốn chi phí pickle và gửi qua lại mà phần tính toán thì ít. 

## 3. Shard

| Chỉ số | Trước khi sửa | Sau khi sửa |
|---|---|---|
| Xử lý đúng một lần | 4809 | 6000 |
| Bị trùng | 619 | 0 |
| Bị mất | 572 | 0 |
| Imbalance | 2.84× | 1.02× |
| Số kiện mỗi rank (0/1/2/3) | 4255 / 619 / 903 / 270 | 1451 / 1528 / 1493 / 1528 |

6000 kiện, 4 process. Cột "trước khi sửa" lấy từ output terminal của `python run.py s2 shard` lúc chưa sửa (file `shard.json` đã bị ghi đè bởi lượt sau khi sửa).

- Lỗi 1 (chỉ xuất hiện khi process không chung bộ nhớ): mỗi process tự tính `hash(key) % 4` để biết kiện nào là của mình. Nhưng `hash()` của `str` trong Python được **random hóa theo từng process** (PYTHONHASHSEED). Nên mỗi process có một "bản đồ" key → rank khác nhau
- Lỗi 2 (lệch tải): khóa chia shard có phân bố không đều.
- Khóa chia mới và vì sao ổn định + đều: dùng ID unique và băm bằng hàm hash cố định, ví dụ `zlib.crc32(id.encode()) % 4` hoặc `int(hashlib.md5(...).hexdigest(), 16) % 4`. Ổn định vì crc32 và md5 cho cùng kết quả ở mọi process, mọi lần chạy, không phụ thuộc seed. Đều vì ID là duy nhất và hàm băm trải đều giá trị, nên mỗi rank nhận khoảng 1500 kiện

## 4. Policy A (CPU) so với Policy B (queue)

Cùng trace seed 1375, cold start 13.5 s (từ `results/s1.json`), 1392 task, SLO chờ 2 s.

| Chỉ số | Policy A · cpu | Policy B · queue |
|---|---|---|
| p95 wait | 96 s | 5 s |
| Tỷ lệ task chờ quá SLO 2 s | 90.7% | 17.5% |
| Worker-seconds | 177 | 410 |
| Late task-seconds (chờ vượt SLO) | 62321 | 542 |
| Chi phí = worker-s + 0.2 × late | 12641.2 | 518.4 |
| Số lần thay đổi scale | 0 | 7 |

- Vì sao CPU không phản ánh hàng đợi IO:  task IO-bound dành gần hết thời gian **chờ** (mạng, disk), lúc chờ thì không dùng CPU.
- Policy B xử lý cold start (worker đang khởi động vs Ready) thế nào: số worker cần = ceil(độ dài hàng đợi / năng lực mỗi worker)
- Đánh đổi chọn được: Policy B tốn **gấp khoảng 2.3 lần worker-seconds** (410 so với 177) để giảm late task-seconds **khoảng 115 lần** (62321 xuống 542)
- Vì sao policy không phụ thuộc trace công khai (seed ẩn):  policy chỉ dùng **tín hiệu quan sát được lúc chạy** (độ dài hàng đợi, số worker Ready hoặc đang khởi động) và các hằng số của hệ thống không hardcode. Với seed khác, các burst đến ở thời điểm khác, policy vẫn phản ứng theo hàng đợi thực tế nên hành vi giữ nguyên.
