# S2 · Findings

Nguồn số liệu: [predictions.yaml](predictions.yaml) (commit `7bc9559`, trước matrix), [matrix.json](../../results/s2/matrix.json), [scale_w1_processes.json](../../results/s2/scale_w1_processes.json), [shard.json](../../results/s2/shard.json), [autoscale_cpu_sim.json](../../results/s2/autoscale_cpu_sim.json), [autoscale_queue_sim.json](../../results/s2/autoscale_queue_sim.json).

Máy đo: cpu count 24 - os: window11 - python 3.12.x · `n_workers` = 8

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

### Các ô đoán sai

<!-- Với mỗi ô sai: mình đã giả định gì, số đo cho thấy điều gì, vì sao. -->

-
-

### Bài học chọn threads / processes / async

<!-- Kết luận của bạn -->

## 2. Amdahl cho W1 processes

| n | Thời gian (s) | S(n) đo được | S(n) theo Amdahl với s đã fit |
|---|---|---|---|
| 1 | 1.747 | 1.00 | |
| 2 | 1.066 | 1.64 | |
| 4 | 0.735 | 2.38 | |
| 8 | 0.574 | 3.04 | |

Công thức: `S(n) = 1 / (s + (1 − s)/n)`

- Cách fit `s`: <!-- bạn tính thế nào -->
- `s` = 
- Speed-up tối đa khi n → ∞ = `1/s` = 
- Phần không song song được gồm những gì: 
- Nếu tăng số task hoặc độ dài mỗi task thì `s` thay đổi thế nào: 

## 3. Shard

| Chỉ số | Trước khi sửa | Sau khi sửa |
|---|---|---|
| Xử lý đúng một lần | | |
| Bị trùng | | |
| Bị mất | | |
| Imbalance | | |

- Lỗi 1 (chỉ xuất hiện khi process không chung bộ nhớ): 
- Lỗi 2 (lệch tải): 
- Khóa chia mới và vì sao ổn định + đều: 

## 4. Policy A (CPU) so với Policy B (queue)

Cùng trace, cùng seed.

| Chỉ số | Policy A · cpu | Policy B · queue |
|---|---|---|
| p95 wait | | |
| Worker-seconds | | |
| Chi phí | | |
| Số lần scale up / down | | |

- Vì sao CPU không phản ánh hàng đợi IO: 
- Policy B xử lý cold start (worker đang khởi động vs Ready) thế nào: 
- Đánh đổi chọn được: 
- Vì sao policy không phụ thuộc trace công khai (seed ẩn): 
