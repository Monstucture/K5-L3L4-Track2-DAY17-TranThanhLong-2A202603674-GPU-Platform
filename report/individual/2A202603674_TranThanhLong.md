# Báo cáo cá nhân · Lab 17

## 1. Thông tin học viên

- Họ và tên: Trần Thanh Long
- MSSV: 2A202603674
- Lớp: L3 - Track 2
- Email: 26ai.longtt2@vinuni.edu.vn
- Link repo bài nộp: https://github.com/Monstucture/K5-L3L4-Track2-DAY17-TranThanhLong-2A202603674-GPU-Platform
- Ngày học Day17 theo lịch lớp: 1/12/2026
- Môi trường S1 và laptop S2: cùng một laptop. Windows 11, CPU 24 nhân, GPU NVIDIA GeForce RTX 5070 Ti Laptop GPU (12 GB, sm_120), driver 617.42, Python 3.12.10, PyTorch 2.11.0+cu128 (CUDA 12.8, cuDNN 9.19). Bằng chứng: [env.json](../../results/env.json), [local.json](../../results/local.json).
- Nguồn S1: **số đo GPU của mình**, chạy trực tiếp trên laptop (không dùng Colab/Kaggle, không dùng fixture dự phòng).

## 2. Tóm tắt cách làm

1. **S1 (GPU):** đo baseline và profile trước khi sửa. Profile cho thấy ~20% thời gian mỗi bước train là chờ dữ liệu. Sau đó sửa từng yếu tố một qua 6 tag (opt1–opt6). Tag được export là **opt6**: infer 11,828 img/s (3.25× baseline), p95 2.9 ms mỗi batch 64, cold start 13.5 s.
2. **S2 (cụm worker):** ghi 9 dự đoán (`n_workers = 8`) và commit trước khi đo matrix. Sửa `demo_spawn.py` và `executors.py` để chạy được dưới `spawn`, rồi đo matrix 12/12 ô. Đo đường scaling W1 processes và fit Amdahl được s ≈ 0.23. Sửa shard (hash ổn định + khóa phân bố đều). Viết `policy_queue` và so với policy CPU trên cùng trace.
3. **S3 (thiết kế):** dùng số đo S1/S2 để thiết kế một chatbot RAG cho tài liệu nội bộ, phục vụ 1,000 req/s ở peak. Thiết kế có 3 tầng (gateway CPU, embedder L4, LLM H100) và 3 manifest.

**Checkpoint:** đã hoàn thành CP1–CP5; `python run.py status` báo 14/14.

**Giới hạn bằng chứng:**
- Chỉ đo trên một laptop Windows; T_cold bị ảnh hưởng nhiều bởi `spawn`.
- Train chỉ chạy 1 epoch và giữa các lần chạy có nhiễu khoảng ±10%.
- Throughput tầng LLM trong S3 là giả định, không đo.

## 3. Kết quả và bằng chứng

### S1 — GPU

Tài liệu: [STACK.md](../../submission/s1/STACK.md), [OPTIMISE.md](../../submission/s1/OPTIMISE.md), [s1.json](../../results/s1.json).

- **Baseline:** tag `baseline`, file [bench_baseline.json](../../results/s1/bench_baseline.json); profile ở [profile_baseline_summary.json](../../results/s1/profile_baseline_summary.json) (data wait 2.56 ms, compute 10.13 ms mỗi bước).
- **Các tag tối ưu:** `opt1`…`opt6`, file [bench_opt1.json](../../results/s1/bench_opt1.json) đến [bench_opt6.json](../../results/s1/bench_opt6.json). Tất cả `valid: true`, agreement 1.0.
- **Tag được export:** `opt6` → `results/s1.json`: X = 11,828.26 img/s, p50 2.16 ms, p95 2.93 ms, T_cold 13.52 s.

| Tag | Thay đổi | Kết quả chính |
|---|---|---|
| opt1 | `NUM_WORKERS` 0 → 5 | train 432 → 517 img/s (+20%), khớp với ~20% chờ dữ liệu trong profile |
| opt2 | `BATCH_SIZE` 16 → 32 | +1.7%, nằm trong nhiễu |
| opt3 | resize trước trong `__init__` | **chậm hơn 11%**, đã hoàn tác |
| opt4 | `persistent_workers=True` | infer p50 −18%; hết lỗi đo do khởi động lại worker |
| opt5 | `INFER_BATCH` 16 → 64 | infer 2.42× baseline (giảm chi phí cố định mỗi lần launch) |
| opt6 | infer fp16 + `channels_last` | infer 3.25× baseline, p95 7.7 → 2.9 ms |

**Thay đổi không giúp ích:** opt3 làm train chậm hơn 11% (517 → 463 img/s). Giả thuyết của mình: trên Windows, mỗi worker `spawn` phải unpickle dataset; sau khi resize trước, dataset lớn gấp ~4 lần (~30 MB → ~123 MB), nên khởi động chậm hơn phần tiết kiệm được. opt2 chỉ tăng 1.7%, nằm trong mức nhiễu ±10% đo được giữa opt4/opt5/opt6 (code train giống nhau nhưng 556 → 502 → 558 img/s).

### S2 — Cụm worker

Tài liệu: [dự đoán ban đầu](../../submission/s2/predictions.yaml), [FINDINGS.md](../../submission/s2/FINDINGS.md), [s2.json](../../results/s2.json).

- **Commit dự đoán trước matrix:** `471bd08` và `11dc6d3` (điền dự đoán, `n_workers = 8`), `7bc9559` (chỉ dịch phần lý do sang tiếng Việt, không đổi số). Matrix được đo sau các commit này.
- **Spawn:** commit `5f67179` sửa guard `if __name__ == "__main__"`, runner pickle được cho process, và runner async; `python run.py s2 spawn` chạy thành công.
- **Matrix:** [matrix.json](../../results/s2/matrix.json), đủ 12/12 ô. Đoán đúng 4/9 ô. Ví dụ đoán sai: W2 threads đo được 8.17× (đoán 5.0×), vì hashlib nhả GIL nên threads chạy song song thật.
- **Scaling:** [scale_w1_processes.json](../../results/s2/scale_w1_processes.json). Speed-up 1.64× / 2.38× / 3.04× ở 2 / 4 / 8 process; fit Amdahl s ≈ 0.23, trần 1/s ≈ 4.4×.
- **Shard:** [shard.json](../../results/s2/shard.json). Trước khi sửa: 619 kiện trùng, 572 kiện mất, imbalance 2.84×. Sau khi sửa: 6,000/6,000 kiện xử lý đúng một lần, imbalance 1.02×.
- **Hai policy** (seed 1375, cold start 13.5 s lấy từ S1): [autoscale_cpu_sim.json](../../results/s2/autoscale_cpu_sim.json), [autoscale_queue_sim.json](../../results/s2/autoscale_queue_sim.json).

| | Policy cpu | Policy queue |
|---|---|---|
| p95 wait | 96 s | 5 s |
| Worker-seconds | 177 | 410 |
| Chi phí | 12,641.2 | 518.4 |

### S3 — Thiết kế scale

Tài liệu: [design.yaml](../../submission/s3/design.yaml), [DESIGN.md](../../submission/s3/DESIGN.md). Manifest:
- [llm-generate.yaml](../../submission/s3/manifests/llm-generate.yaml): Deployment + Service + PDB
- [llm-autoscale.yaml](../../submission/s3/manifests/llm-autoscale.yaml): KEDA ScaledObject theo queue depth
- [embedder.yaml](../../submission/s3/manifests/embedder.yaml): Deployment + Service

**Ứng dụng:** chatbot RAG trả lời câu hỏi của nhân viên về tài liệu nội bộ.

`python run.py s3 check`: 23/23. 

## 4. Quyết định kỹ thuật

- **Export opt6 thay vì opt5:** opt6 tăng infer 34% và giảm p95 62% mà agreement vẫn 1.0, tức là fp16 không đổi dự đoán nào trong 2,000 ảnh. Cái giá phải trả là không có.
- **`INFER_BATCH = 64` thay vì 128:** tập test có 2,000 ảnh. Batch 64 cho 32 batch, đủ ≥ 20 để p95 có nghĩa; batch 128 chỉ cho 16 batch.
- **Hoàn tác opt3:** số đo cho thấy chậm hơn, dù về lý thuyết resize một lần nghe hợp lý hơn.
- **Policy queue:** số worker cần = ⌈độ dài hàng đợi / năng lực mỗi worker⌉, có tính cả worker đang khởi động để không scale thừa trong lúc cold start. Policy chỉ dùng tín hiệu quan sát được lúc chạy, không hard-code theo trace công khai. `grade` cho thấy chi phí bằng 0.51–0.79× tham chiếu trên 6 seed công khai.
- **S3 scale tầng LLM theo queue depth, không theo CPU:** dựa trực tiếp vào S2 (p95 chờ 5 s so với 96 s).

**Một con số tôi bảo vệ được: T_cold = 13.52 s.**
- Đo ở đâu: tag opt6, [bench_opt6.json](../../results/s1/bench_opt6.json); đơn vị là giây, tính từ lúc tạo model/DataLoader đến khi có kết quả infer đầu tiên.
- Vì sao lớn: baseline chỉ có 0.08 s; số tăng lên vì 5 worker DataLoader khởi động bằng `spawn` trên Windows, mỗi worker mở Python mới và import lại module.
- Khi điều kiện đổi: giảm `NUM_WORKERS` thì T_cold giảm nhưng train chậm lại (opt1 cho thấy worker mang lại +20%); chạy trên Linux với `fork` thì T_cold sẽ nhỏ hơn nhiều.
- Tác động trong S2: cold start dài làm policy CPU phản ứng trễ.
- Tác động trong S3: headroom của embedder là λ·T_cold = 1,000 × 13.5 = 13,500 request.

## 5. Khó khăn và cách xử lý

- **Infer img/s tụt từ 3,645 xuống ~150 sau opt1.**
  - Dấu hiệu: p50 vẫn tốt, chỉ img/s xấu đi.
  - Nguyên nhân: vòng đo tạo iterator mới, nên thời gian khởi động 5 worker (`spawn`) bị tính vào.
  - Xử lý: `persistent_workers=True` (opt4). Từ đó dùng p50 để so sánh infer.
- **Không phân biệt được cải thiện thật với nhiễu khi so train.**
  - Dấu hiệu: opt4, opt5, opt6 có cùng code train nhưng cho 556 / 502 / 558 img/s.
  - Xử lý: coi dao động ±10% là nhiễu và chỉ công nhận opt1 là cải thiện train rõ ràng.
- **S2 process/async không chạy dưới `spawn`.**
  - Dấu hiệu: lỗi khi process con import lại module, và hàm runner không pickle được.
  - Xử lý: thêm guard `__main__`, chuyển runner thành hàm top-level pickle được (commit `5f67179`). Sau đó `s2 spawn` chạy thành công và matrix đủ 12/12.
- **Shard mất/trùng kiện.**
  - Nguyên nhân: `hash()` của `str` được random hóa theo từng process (PYTHONHASHSEED), nên mỗi process tính ra một "bản đồ" key → rank khác nhau.
  - Xử lý: dùng hàm hash cố định trên ID duy nhất. Kiểm tra lại: 6,000/6,000 kiện, imbalance 1.02×.
- **`shard.json` trước khi sửa bị ghi đè**, nên cột "trước khi sửa" trong FINDINGS lấy từ output terminal; đã ghi chú rõ trong FINDINGS.

## 6. Tự đánh giá

**Đối chiếu checkpoint:**

| CP | Trạng thái | Bằng chứng |
|---|---|---|
| CP1 | Đạt | `env.json`, `local.json`; spawn, IO và Python ≥ 3.11 đều ok |
| CP2 | Đạt | baseline + 6 lượt tối ưu hợp lệ, profile, STACK, OPTIMISE, `s1.json` |
| CP3 | Đạt | dự đoán commit trước matrix, matrix 12/12, scaling 1/2/4/8, Amdahl s ≈ 0.23 |
| CP4 | Đạt | shard đúng (imbalance 1.02×), hai policy, `s2.json` |
| CP5 | Đạt | design.yaml, DESIGN.md, 3 manifest, `s3 check` 23/23 |

**Kết quả tự kiểm:**
- `python run.py status`: 14/14.
- `python run.py grade`: 67/67 điểm script

**Điểm yếu mình tự thấy:**
- Không chắc opt3 tại sao chậm hơn lẽ ra phải nhanh hơn chút mà số thực chạy lại chậm
- Chi phí chỉ là giả định không chắc chi phí thật

**Công cụ AI đã dùng:**
- Claude Code (Anthropic):
  - Hỗ trợ tra cứu phiên bản CUDA mà driver hỗ trợ (STACK.md).
  - Soạn bản nháp DESIGN.md của S3 từ design.yaml và số đo của mình.
  - Soạn bản nháp báo cáo này.
- Phần tự kiểm chứng:
  - Mọi con số đều đối chiếu lại với các file trong `results/`.
  - Các công thức sizing được `s3 check` tính lại.
  - Hỏi về giả định và hỏi và đối chiếu các khái niệm

## 7. Tài liệu tham khảo

- Repo đề bài [VinUni-AI20k/K5-L3L4-Track2-Day17-GPU-Platform](https://github.com/VinUni-AI20k/K5-L3L4-Track2-Day17-GPU-Platform): code starter, `docs/`, bộ chấm.
