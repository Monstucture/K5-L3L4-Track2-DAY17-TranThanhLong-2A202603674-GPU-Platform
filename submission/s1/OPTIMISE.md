# OPTIMISE · S1

**MSSV:** 2A202603674
**GPU:** NVIDIA GeForce RTX 5070 Ti Laptop GPU (sm_120) · torch 2.11.0+cu128 · Windows 11

Số liệu lấy từ `results/s1/bench_*.json` và `results/s1/profile_baseline_summary.json`. 

## Tổng hợp

| Tag | Dựa trên | Thay đổi | Train img/s | Epoch (s) | Loss tail | Infer img/s | Infer p50 (ms) | Infer p95 (ms) | Cold (s) |
|---|---|---|---|---|---|---|---|---|---|
| baseline | — | — | 432.0 | 23.15 | 1.875 | 3645 | 1.873 | 5.233 | 0.08 |
| opt1 | baseline | `NUM_WORKERS` 0 → 5 | 517.4 | 19.33 | 1.899 | 151* | 1.722 | 3.421 | 12.26 |
| opt2 | opt1 | `BATCH_SIZE` 16 → 32 | 526.3 | 19.00 | 1.693 | 139* | 2.681 | 3.997 | 12.66 |
| opt3 | opt1 | resize trước trong `__init__` | 462.9 | 21.60 | 1.865 | 148* | 2.711 | 4.202 | 12.18 |
| opt4 | opt2 | `persistent_workers=True` | **556.0** | **17.99** | 1.690 | 4865 | 2.207 | 3.615 | 13.24 |
| opt5 | opt4 | `INFER_BATCH` 16 → 64 | 501.6 | 19.94 | 1.715 | 8826 | 3.288 | 7.695 | 15.90 |
| opt6 | opt5 | infer fp16 + `channels_last` | 557.7 | 17.93 | 1.726 | **11828** | 2.162 | 2.925 | 13.52 |

Tất cả các tag đều `valid: true` và agreement = 1.0. p50/p95 là thời gian **mỗi batch**; opt5 có batch 64 nên không so trực tiếp với các tag batch 16.

## Baseline (tag: `baseline`)

- Cấu hình: `IMAGE_SIZE 64`, `BATCH_SIZE 16`, `INFER_BATCH 16`, `NUM_WORKERS 0`
- Train: **432 img/s**, epoch 23.15 s, loss tail 1.875
- Infer: 3645 img/s, p50 1.873 ms, p95 5.233 ms, cold start 0.08 s
- Profile (40 bước): data wait **2.56 ms**, compute **10.13 ms** mỗi bước

**Nút thắt xác định trước khi sửa:** dữ liệu được nạp trên luồng chính (`NUM_WORKERS 0`), GPU phải đợi batch kế tiếp. Profile cho thấy khoảng **20%** thời gian mỗi bước là chờ dữ liệu (2.56 / 12.69 ms), ~80% là tính toán trên GPU.

## opt1 · Tăng số worker của DataLoader

- **Nút thắt thấy được:** chờ dữ liệu ~20% mỗi bước (profile baseline).
- **Thay đổi:** `NUM_WORKERS` từ `0` lên `5`. Không đổi gì khác.
- **Kết quả:** train 432 → **517 img/s (+20%)**, epoch 23.15 → 19.33 s. Infer p50 1.873 → 1.722 ms. Loss tail 1.875 → 1.899 (tăng nhẹ).
- **Vì sao:** mức tăng ~20% khớp với tỉ lệ chờ dữ liệu trong profile, nên đây đúng là nút thắt.
- **Lưu ý về infer img/s:** số này giảm từ 3645 xuống 151 img/s, nhưng đây là lỗi đo. Vòng đo trong `bench.py` tạo iterator mới cho DataLoader, nên thời gian khởi động 5 worker trên Windows (`spawn`) bị tính vào `img_s`. Vì vậy dùng **p50** (chỉ tính bước model) để so sánh infer.
- **Đánh đổi:** cold start tăng từ 0.08 s lên 12.26 s, vì cold start bao gồm việc khởi động worker. Đây là con số T_cold mà S2/S3 dùng.

## opt2 · Tăng `BATCH_SIZE` (thay đổi gần như không giúp ích)

- **Nút thắt giả thuyết:** compute chiếm ~80% mỗi bước với batch 16; tôi đoán chi phí cố định mỗi bước là lớn, nên batch lớn hơn sẽ giúp.
- **Thay đổi:** `BATCH_SIZE` từ `16` lên `32`, giữ `NUM_WORKERS = 5`.
- **Kết quả:** train 517 → 526 img/s (**+1.7%**), epoch 19.33 → 19.00 s. Infer p50 1.722 → 2.681 ms (không đổi `INFER_BATCH`, nên khả năng cao là nhiễu).
- **Vì sao không giúp nhiều:** gấp đôi batch chỉ tăng ~2% thông lượng, nằm trong mức nhiễu giữa các lần chạy. Giả thuyết "chi phí cố định mỗi bước" không được xác nhận.
- **Về loss:** loss tail giảm 1.899 → 1.693, nhưng số bước giảm một nửa (625 → 313) nên không so sánh trực tiếp được với opt1.

## opt3 · Resize trước trong `ParcelImages.__init__` (thay đổi không giúp ích)

- **Nút thắt giả thuyết:** `__getitem__` resize bằng PIL cho từng ảnh ở mỗi lần truy cập; làm một lần trong `__init__` sẽ giảm tải cho worker.
- **Thay đổi:** resize toàn bộ ảnh một lần trong `__init__` (cùng PIL bilinear), `__getitem__` chỉ còn `ToTensor` + `Normalize`. Dựa trên cấu hình opt1 (`BATCH_SIZE 16`, `NUM_WORKERS 5`).
- **Kết quả:** train 517 → **463 img/s (−11%)**, epoch 19.33 → 21.60 s. Infer p50 1.722 → 2.711 ms. Agreement vẫn 1.0, loss tail 1.865.
- **Vì sao chậm hơn (giả thuyết, chưa kiểm chứng):** trên Windows, worker khởi động bằng `spawn` và nhận bản sao dataset đã pickle. Trước đây dataset giữ ảnh gốc 32×32 (~30 MB); sau khi resize trước, dataset giữ ảnh 64×64 (~123 MB). Mỗi worker trong 5 worker phải unpickle lượng dữ liệu gấp ~4 lần, nên khởi động chậm hơn và bù mất phần tiết kiệm từ việc bỏ resize.
- **Quyết định:** hoàn tác thay đổi này.

## opt4 · Giữ worker sống qua các lần lặp (`persistent_workers=True`)

- **Nút thắt thấy được:** mỗi lần tạo iterator mới, DataLoader khởi động lại 5 worker. Trên Windows (`spawn`) việc này tốn thời gian và bị tính vào vòng đo.
- **Thay đổi:** thêm `persistent_workers=True` vào `train_loader()` và `infer_loader()`. Dựa trên cấu hình opt2 (`BATCH_SIZE 32`, `NUM_WORKERS 5`).
- **Kết quả:** train 526 → **556 img/s (+5.6%)**, epoch 19.00 → 17.99 s. Infer p50 2.681 → **2.207 ms (−18%)**, p95 3.997 → 3.615 ms. Loss tail 1.693 → 1.690. Agreement 1.0.
- **Vì sao:** infer có vòng đo tạo iterator mới; trước đây phải trả chi phí khởi động worker, giờ không còn. Vì vậy infer `img_s` tăng từ 139 lên 4865 img/s; phần lớn mức tăng này là do hết lỗi đo, không phải mô hình nhanh hơn. p50 là con số công bằng để so sánh.
- **Lưu ý:** train chỉ chạy một epoch, nên về lý thuyết `persistent_workers` không có lợi cho train. opt5 xác nhận điều này: phần train của opt5 giống hệt opt4 nhưng chỉ đạt 501.6 img/s (so với 556.0). Vậy mức tăng 5.6% nằm trong nhiễu giữa các lần chạy (xem opt5).
- **Cold start:** 12.66 → 13.24 s, coi là nhiễu vì đường cold start không đổi.
- **p50 so với baseline:** p50 của opt4 (2.207 ms) vẫn **chậm hơn** baseline (1.873 ms) dù code infer không đổi. Tôi chưa xác định được nguyên nhân; có thể là 5 worker process tranh CPU với luồng chính khi launch kernel, hoặc nhiễu.

## opt5 · Tăng `INFER_BATCH` từ 16 lên 64

- **Nút thắt thấy được:** ở batch 16, mỗi bước infer mất ~2.2 ms cho 16 ảnh 64×64. ResNet-18 với ảnh nhỏ như vậy tính toán rất ít, nên thời gian chủ yếu là chi phí cố định mỗi lần launch (gọi kernel, đồng bộ), không phải tính toán. Code infer (`prepare_for_inference`, `infer_step`) chưa được tối ưu ở các tag trước.
- **Thay đổi:** `INFER_BATCH` từ `16` lên `64`. Không đổi gì khác so với opt4.
- **Chọn 64 thay vì 128:** tập test có 2000 ảnh. Bench chỉ tính p95 thật khi có ≥ 20 batch; nếu ít hơn, p95 bằng batch chậm nhất. Batch 64 cho 32 batch; batch 128 chỉ cho 16.
- **Kết quả:**

| Chỉ số | baseline | opt4 | opt5 |
|---|---|---|---|
| Infer img/s | 3645 | 4865 | **8826** |
| Speed-up so với baseline | 1.00× | 1.33× | **2.42×** |
| p50 mỗi batch (ms) | 1.873 | 2.207 | 3.288 |
| p95 mỗi batch (ms) | 5.233 | 3.615 | 7.695 |
| Thời gian mỗi ảnh tại p50 (ms) | 0.117 | 0.138 | **0.051** |
| Cold start (s) | 0.08 | 13.24 | 15.90 |
| Agreement | 1.0 | 1.0 | 1.0 |

- **Vì sao:** mỗi batch lâu hơn (2.2 → 3.3 ms) nhưng chứa gấp 4 lần số ảnh, nên thời gian mỗi ảnh giảm ~63%. Điều này xác nhận nút thắt là chi phí cố định mỗi lần launch.
- **Đánh đổi:** latency mỗi batch tăng (p95 7.7 ms). Với SLO 200 ms ở phần ③ thì vẫn còn rất xa giới hạn, nên batch 64 phù hợp.
- **Nút thắt tiếp theo:** trong vòng đo của opt5, phần model chỉ chiếm 0.126 s trên tổng 0.227 s; ~45% còn lại chủ yếu là nạp dữ liệu (chưa profile để xác nhận). Vì vậy giảm thời gian tính toán (ví dụ fp16) sẽ chỉ cải thiện phần 0.126 s.
- **Nhiễu của train:** phần train của opt5 giống hệt opt4 (chỉ `INFER_BATCH` thay đổi), nhưng train giảm 556.0 → 501.6 img/s và loss 1.690 → 1.715. Vậy dao động giữa các lần chạy là khoảng ±10%. Các mức tăng train của opt2 (+1.7%) và opt4 (+5.6%) nằm trong nhiễu; chỉ opt1 (+20%) là cải thiện rõ ràng.

## opt6 · Infer bằng fp16 + `channels_last`

- **Nút thắt thấy được:** sau opt5, phần model chiếm ~55% vòng đo infer (0.126 / 0.227 s). Infer vẫn chạy fp32 với layout NCHW, nên chưa dùng tensor core của GPU (sm_120).
- **Thay đổi:** trong `prepare_for_inference`, chuyển model sang `channels_last`; trong `infer_step`, chuyển input sang `channels_last` và chạy trong `torch.autocast(dtype=torch.float16)`. Không đổi gì khác so với opt5.
- **Lưu ý về quy tắc "một thay đổi":** tag này gộp hai thứ (độ chính xác fp16 và layout `channels_last`). Tôi coi đây là một thay đổi về cách tính toán của infer, vì `channels_last` chủ yếu có lợi khi đi cùng fp16 trên tensor core. Nếu tách riêng thì cần thêm một tag.
- **Kết quả:**

| Chỉ số | opt5 | opt6 | Thay đổi |
|---|---|---|---|
| Infer img/s | 8826 | **11828** | +34% |
| Speed-up so với baseline | 2.42× | **3.25×** | |
| p50 mỗi batch (ms) | 3.288 | **2.162** | −34% |
| p95 mỗi batch (ms) | 7.695 | **2.925** | −62% |
| Thời gian model trong vòng đo (s) | 0.126 | **0.070** | −44% |
| Thời gian ngoài model (s) | 0.101 | 0.099 | không đổi |
| Cold start (s) | 15.90 | 13.52 | |
| Agreement | 1.0 | 1.0 | |

- **Vì sao:** fp16 + `channels_last` cho phép convolution chạy trên tensor core, nên bước model giảm 44%. Agreement vẫn 1.0 với tham chiếu fp32: fp16 không làm đổi dự đoán nào trong 2000 ảnh.
- **Nút thắt tiếp theo:** thời gian ngoài model không đổi (~0.10 s) và giờ chiếm ~59% vòng đo. Nạp dữ liệu (resize PIL từng ảnh trong worker) có lẽ là nút thắt tiếp theo của infer; chưa profile để xác nhận.
- **Nhiễu của train:** phần train của opt6 giống hệt opt5 nhưng đạt 557.7 img/s (so với 501.6), xác nhận dao động ±10% giữa các lần chạy.

## Thay đổi không giúp ích

- **opt3 (resize trước):** chậm hơn 11% so với opt1, xem giải thích ở trên.
- **opt2 (batch 32):** chỉ tăng ~2%, trong mức nhiễu ±10% đo được ở opt5.

## Kết luận

- **Cấu hình cuối cùng: opt6** (`BATCH_SIZE 32`, `NUM_WORKERS 5`, `persistent_workers=True`, `INFER_BATCH 64`, infer fp16 + `channels_last`). Infer **11828 img/s (3.25× baseline)**, p50 2.162 ms, p95 2.925 ms mỗi batch 64, agreement 1.0. Đây là tag được export sang `results/s1.json`.
- **Train:** tốt nhất 557.7 img/s ở opt6 (1.29× baseline), nhưng code train giống hệt từ opt4. Cải thiện rõ ràng duy nhất là **opt1** (thêm worker, +20%), khớp với tỉ lệ chờ dữ liệu ~20% trong profile. Các thay đổi train sau đó nằm trong nhiễu ±10%.
- **Infer:** hai bước chính là **opt5** (batch 16 → 64, giảm chi phí cố định mỗi lần launch: 1.33× → 2.42×) và **opt6** (fp16 + `channels_last` trên tensor core: 2.42× → 3.25×).
- **Đánh đổi chính:** thêm worker làm cold start tăng từ 0.08 s lên khoảng 12–16 s trên Windows (`spawn` khởi động 5 process). Đây là T_cold mà S2/S3 sử dụng.
- **Bước tiếp theo có thể thử:** giảm thời gian nạp dữ liệu cho infer (giờ chiếm ~59% vòng đo); mixed precision cho train vì compute chiếm ~80% mỗi bước train.
