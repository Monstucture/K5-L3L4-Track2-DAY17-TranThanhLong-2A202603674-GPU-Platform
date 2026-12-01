# RAG chatbot on internal docs

> Các con số ở đây phải khớp với [design.yaml](design.yaml). Manifest nằm trong [manifests/](manifests/).

**Bằng chứng của mình dùng trong bài** (copy từ kết quả đo, không sửa):

| Nguồn | Con số | File |
|---|---|---|
| S1 | Throughput inference 11,828 img/s (batch 64), p95 2.9 ms | [results/s1.json](../../results/s1.json) |
| S1 | Cold start 13.5 s | [results/s1.json](../../results/s1.json) |
| S2 | Amdahl W1 processes: s ≈ 0.23, speed-up 3.04× ở 8 process | [FINDINGS.md](../s2/FINDINGS.md) |
| S2 | p95 chờ: policy queue 5 s so với policy cpu 96 s | [results/s2.json](../../results/s2.json) |

## 1. Ứng dụng và tải

- **Ai dùng, dùng để làm gì:** nhân viên công ty (~20k người) hỏi về chính sách, quy trình, wiki nội bộ. Câu trả lời do LLM sinh ra, dựa trên các đoạn tài liệu được truy xuất (có trích nguồn). Hiện tại là prototype chạy trên laptop cho 1 người.
- **Đường đi của một request:**
  1. Gateway: xác thực SSO, kiểm tra semantic cache (≈10% câu hỏi lặp lại được trả lời ngay).
  2. Embedder (GPU): biến câu hỏi thành vector.
  3. Retrieval (CPU): vector search top-k trong index, lọc theo quyền truy cập, ghép prompt (~2,000 token).
  4. LLM (GPU): sinh câu trả lời ~250 token, stream về người dùng.
  5. Ngoài luồng request: Job ingest chạy định kỳ, embed lại tài liệu mới vào index.
- **λ peak:** 1,000 req/s · **peak/trung bình:** 5 (trung bình ≈ 200 req/s) · **SLO p95:** 200 ms cho time-to-first-token (TTFT). Câu trả lời đầy đủ mất ~4 s nhưng được stream, nên người dùng cảm nhận TTFT chứ không phải tổng thời gian.
- **Vì sao tin giả định này:** 20k nhân viên, tải dồn vào giờ hành chính (9–11h, 14–16h). Lúc cao điểm, mỗi người dùng đang hoạt động hỏi khoảng 1 câu / 20 s (hỏi tiếp, hỏi lại, mở nhiều tab). Đây là ước lượng chứ chưa đo; khi chạy pilot với 1 phòng ban sẽ đo lại λ thật.
- **Nếu giả định sai (tải gấp 3 = 3,000 req/s):**
  - LLM là tầng vỡ trước: cần `⌈2,700 / 14⌉ = 193` H100 thay vì 65, vượt quota GPU. Phản ứng: rate-limit theo user, đẩy phần vượt sang model nhỏ hơn hoặc trả lời từ cache, và tăng tỉ lệ semantic cache.
  - Embedder: `⌈3,000 / 1,400⌉ = 3` L4, scale được dễ.
  - Gateway: `⌈3,000 / 90⌉ = 34` pod CPU, rẻ, không đáng lo.
  - Nếu tải chỉ bằng 1/3: min 4 replica LLM vẫn đủ, chi phí cố định chiếm phần lớn (xem mục 8, điểm hòa vốn).

## 2. Nút thắt nằm ở đâu, và bạn biết bằng cách nào

| Bước | GPU / CPU / IO-bound | Bằng chứng (số từ S1/S2) |
|---|---|---|
| Gateway + retrieval (auth, cache, vector search, ghép prompt) | CPU-bound (Python) | S2: W1 processes chỉ đạt speed-up 3.04× ở 8 process, Amdahl s ≈ 0.23 → trần 1/s ≈ 4.4×. Vì vậy một pod không thể scale vô hạn bằng cách thêm process: giới hạn 8 process/pod (~150 req/s) rồi scale ngang bằng thêm pod. |
| Embedder (model embedding nhỏ) | GPU-bound, nhưng rất nhẹ | S1: 11,828 img/s ở batch 64, p95 2.9 ms. Model embedding text nhỏ cũng cỡ đó; mình giảm ~6× cho an toàn → 2,000 req/s/GPU, nên 1 GPU đã thừa cho peak 1,000 req/s. |
| LLM generate | GPU-bound (băng thông bộ nhớ + KV cache) | Đây là tầng đắt nhất: 4 s/request, 65 GPU ở peak. S2: scale theo hàng đợi cho p95 chờ 5 s, scale theo CPU cho 96 s. GPU server có CPU gần như rảnh nên CPU không phản ánh tải. |
| Ingest index | IO-bound (đọc tài liệu, ghi vector DB) | Chạy batch, không nằm trên đường request; không ảnh hưởng SLO. |

## 3. Sizing

Công thức: `replicas = ⌈λ·share / (X·ρ)⌉` · `L = λW` · headroom `λ·T_cold`

| Tầng | λ·share | X (rps/replica) | ρ | replicas peak | replicas min | W (s) | L = λW | T_cold (s) | λ·T_cold |
|---|---|---|---|---|---|---|---|---|---|
| gateway-retrieval | 1,000 | 150 | 0.6 | ⌈11.1⌉ = 12 | 3 | 0.05 | 50 | 10 | 10,000 |
| embedder | 1,000 | 2,000 | 0.7 | ⌈0.71⌉ = 1 | 1 | 0.02 | 20 | 13.5 | 13,500 |
| llm-generate | 900 | 20 | 0.7 | ⌈64.3⌉ = 65 | 4 | 4.0 | 3,600 | 90 | 81,000 |

- **Cách tính X cho tầng GPU từ số S1:** S1 đo X = 11,828 img/s ở batch 64 với model ảnh trên một GPU laptop. Embedder dùng model text nhỏ cỡ tương đương; mình chia ~6× để trừ hao (tokenize, độ dài câu khác nhau, batch không đầy) → X = 2,000 req/s. Tầng LLM không suy ra được từ S1 (model khác hẳn) nên dùng giả định: vLLM chạy model 8B trên 1 H100 đạt ~5,000 output token/s tổng, mỗi câu trả lời ~250 token → X = 20 req/s/replica.
- **Cách tính X cho tầng CPU từ số S2:** ~50 req/s cho 1 process Python. Theo Amdahl đo ở S2, 8 process cho 3.04× → ~150 req/s/pod.
- **ρ:** CPU chọn 0.6 vì Python dao động, cần chỗ trống cho GC/spike. GPU chọn 0.7: cao hơn 0.7 thì hàng đợi trong vLLM dài ra rất nhanh và TTFT vượt SLO.
- **Headroom λ·T_cold nghĩa là gì với hệ thống này:** nếu tầng LLM cần thêm replica giữa cơn tải thì trong 90 s chờ pod mới lên, sẽ có tới 900 × 90 = 81,000 request đổ vào hệ thống hiện có. Không thể đệm chừng đó trong hàng đợi mà vẫn giữ TTFT 200 ms. Vì vậy: (1) scale trước theo lịch (cron pre-warm 8:45 lên 30 replica), (2) scale theo queue để phản ứng sớm, (3) giữ weights trên PVC dùng chung để T_cold không tăng thêm thời gian tải 16 GB. Embedder (13.5 s, số đo S1) và gateway (10 s) có headroom nhỏ hơn nhiều, nên luôn giữ ít nhất 1 replica thừa.
- **VRAM = weights + KV cache (Llama 3.1 8B, fp16, trên H100 80 GB):**
  - Weights: 8B × 2 byte ≈ 16 GB.
  - KV cache mỗi token: 32 layer × 8 KV head × 128 dim × 2 (K và V) × 2 byte = 128 KiB.
  - Ngân sách: 80 GB × 0.90 (`--gpu-memory-utilization`) − 16 GB ≈ 56 GB cho KV → ~430k token.
  - Tải thường: 3,600 request đang xử lý / 65 replica ≈ 55 request/replica × ~2,250 token ≈ 124k token ≈ 16 GB KV → còn dư nhiều.
  - Trường hợp xấu: 128 seq (`--max-num-seqs`) × 8,192 token (`--max-model-len`) ≈ 1M token ≈ 137 GB > 56 GB → vLLM phải preempt. Đây là failure mode #1.

## 4. Kiến trúc (vẽ đi)

```mermaid
flowchart LR
  user[Nhân viên<br/>browser / Slack] --> gw[gateway-retrieval<br/>Deployment CPU<br/>3..12 pod]
  gw -- cache hit 10% --> user
  gw --> emb[embedder<br/>InferenceService<br/>1 L4]
  gw --> vdb[(Vector DB<br/>index tài liệu)]
  gw -- prompt + chunks --> q[[hàng đợi vLLM<br/>num_requests_waiting]]
  q --> llm[llm-generate<br/>InferenceService<br/>4..65 H100]
  llm -- stream token --> user
  docs[(Wiki / SharePoint)] --> ingest[ingest<br/>Job / CronJob<br/>dùng chung L4]
  ingest --> vdb
  prom[Prometheus] -. queue depth .-> keda[KEDA]
  keda -. scale .-> llm
```

| Tầng | Loại (Deployment / InferenceService / Job / serverless) | Scale theo tín hiệu | Vì sao không dùng CPU (nếu không) |
|---|---|---|---|
| gateway-retrieval | Deployment (CPU) | concurrency (request đang xử lý / pod) | Tầng này đúng là CPU-bound, nhưng concurrency phản ánh tải sớm hơn CPU%: CPU% chỉ tăng sau khi request đã dồn ứ. |
| embedder | InferenceService (1 L4) | concurrency | GPU-bound: CPU% của pod gần như phẳng dù GPU đã đầy. Thực tế 1 replica đủ cho peak, autoscale chỉ là dự phòng. |
| llm-generate | InferenceService / Deployment + KEDA | queue_depth (`vllm:num_requests_waiting`) + cron pre-warm | S2: scale theo queue cho p95 chờ 5 s, theo CPU cho 96 s. CPU của pod vLLM rảnh trong khi GPU bão hòa, nên HPA theo CPU sẽ không bao giờ scale kịp. |
| ingest | Job (CronJob mỗi đêm) | không scale, chạy theo lịch | Batch, không có SLO; chạy lúc đêm để dùng GPU rảnh. |

## 5. GPU: loại nào, bao nhiêu, chia sẻ thế nào

- **Loại GPU và lý do:**
  - LLM → **H100 80 GB**: model 8B fp16 cần 16 GB weights cộng KV cache cho ~55 request đồng thời/replica. Tốc độ sinh token phụ thuộc băng thông HBM, và H100 có băng thông cao nhất. GPU nhỏ hơn (L4 24 GB) chỉ còn ~5 GB cho KV, nên batch nhỏ và throughput/USD kém hơn (xem mục 8).
  - Embedder → **L4**: model embedding chỉ vài trăm MB, 1 L4 rẻ đã đủ 2,000 req/s; dùng H100 cho việc này là lãng phí.
- **Số lượng:** min 1 L4 + 4 H100; peak 1 L4 + 65 H100.
- **Dedicated / time-slicing / MPS / MIG, vì sao:**
  - LLM: **dedicated**, mỗi replica 1 GPU nguyên. vLLM đã tự batch nhiều request trên một GPU và cần gần hết VRAM cho KV cache, nên chia GPU chỉ làm giảm KV cache và tăng preemption.
  - Embedder: **dedicated** khi serving. Đêm thì Job ingest dùng **time-slicing** trên chính L4 đó (tải serving ban đêm gần 0). L4 không hỗ trợ MIG. Nếu chuyển sang A100/H100 thì có thể cắt 1 slice MIG `1g.10gb` cho embedder để cách ly bộ nhớ.
- **Có nhiều team dùng chung không, quota (Kueue):** cluster GPU dùng chung với team ML khác (fine-tune, đánh giá model).
  - `ClusterQueue` của chatbot được bảo đảm 30 H100 (đủ cho mức cron pre-warm) và được mượn (borrowing) tới 65 khi team khác không dùng.
  - Job ingest và fine-tune của team khác ở `LocalQueue` priority thấp, có thể bị preempt khi serving cần GPU.

## 6. Manifest (đặt trong manifests/)

| File | Resource | Ghi chú (GPU, readinessProbe, autoscale) |
|---|---|---|
| [llm-generate.yaml](manifests/llm-generate.yaml) | Deployment + Service + PodDisruptionBudget | `nvidia.com/gpu: 1` trên node H100. `startupProbe` cho phép tới 5 phút cold start; `readinessProbe` `/health` chỉ đạt khi weights đã nạp lên GPU. `--max-model-len=8192`, `--max-num-seqs=128` để giới hạn KV cache. Weights đọc từ PVC dùng chung. PDB `minAvailable: 3`. `terminationGracePeriodSeconds: 60` để stream đang chạy kịp xong. |
| [llm-autoscale.yaml](manifests/llm-autoscale.yaml) | KEDA ScaledObject | Scale 4..65 theo `sum(vllm:num_requests_waiting)` với ngưỡng 10. Có cron pre-warm 30 replica từ 8:45 đến 17:00 các ngày thường. `cooldownPeriod: 300` để không scale down rồi lại phải trả 90 s cold start. |
| [embedder.yaml](manifests/embedder.yaml) | Deployment + Service | `nvidia.com/gpu: 1` trên node L4. `readinessProbe` `/health` sau ~10 s (S1 T_cold 13.5 s). Label `model-version` được pin để khớp với Job ingest (failure mode #4). |

## 7. Khi nó hỏng

| # | Tình huống (riêng của app này) | Phát hiện bằng metric nào | Phản ứng |
|---|---|---|---|
| 1 | KV cache đầy trên llm-generate (nhiều prompt dài cùng lúc): vLLM preempt request, TTFT vượt SLO | `vllm:gpu_cache_usage_perc > 0.95` và `vllm:num_preemptions_total` tăng | Giới hạn `max_num_seqs`, trả 429 cho prompt > 8k token, cắt top-k chunk, scale out theo queue_depth |
| 2 | Cơn tải lúc 9h đến trong khi pod mới cần 90 s cold start (λ·T_cold ≈ 81,000 request) | p95 queue wait > 2 s và có pod llm ở trạng thái Pending | Cron pre-warm trước 9h/14h; phần vượt chuyển sang semantic cache hoặc model nhỏ hơn; trả "hệ thống đang bận" thay vì timeout |
| 3 | Job ingest lỗi, index cũ: bot trả lời theo chính sách đã hết hiệu lực (sai mà không báo lỗi) | `index_last_updated` cũ > 24 h; top-1 similarity trung bình giảm | Cảnh báo owner, tiếp tục phục vụ snapshot index tốt gần nhất, chạy lại Job; hiển thị ngày cập nhật tài liệu trong câu trả lời |
| 4 | Version model embedding ở index khác version ở query (ai đó update embedder): retrieval trả về rác, LLM bịa | Mean top-1 cosine similarity tụt dưới ngưỡng baseline | Pin label version ở cả Job ingest và serving; rollback image serving; chỉ đổi model kèm re-index toàn bộ |

## 8. Chi phí và một phương án rẻ hơn

| | Giá trị | Cách tính |
|---|---|---|
| Giá GPU-giờ (USD) | 2.5 | H100 on-demand, là chi phí chính. Tính cả L4 theo giá H100 nên đây là cận trên. |
| GPU-giờ/ngày tối thiểu | 120 | (1 L4 + 4 H100) × 24 h → $300/ngày |
| GPU-giờ/ngày peak | 1,584 | (1 + 65) × 24 h, nếu chạy peak cả ngày → $3,960/ngày |
| USD / 1,000 request | 0.046 | Autoscale bám tải: trung bình ~66/5 ≈ 13.2 GPU × 24 h × $2.5 = $792/ngày ÷ (200 req/s × 86,400 = 17.28M req/ngày) |

- **Phương án rẻ hơn:** dùng LLM API trả theo token (model nhỏ cỡ 8B của nhà cung cấp) cho tầng generate, chỉ tự host gateway + embedder. Giả định giá $0.15 / 1M token input và $0.60 / 1M token output. Một request ~2,000 token input + 250 output → $0.0003 + $0.00015 = **$0.45 / 1,000 request**, không có chi phí cố định.
- **Cái giá phải trả:** tài liệu nội bộ phải gửi ra ngoài công ty (cần hợp đồng xử lý dữ liệu, có thể bị chặn bởi chính sách bảo mật); phụ thuộc rate limit và độ trễ mạng của nhà cung cấp, nên TTFT không kiểm soát được; không fine-tune hay chỉnh vLLM được.
- **Điểm hòa vốn giữa hai phương án:** tự host có chi phí sàn $300/ngày (4 H100 + 1 L4 luôn bật), sau đó chỉ ~$0.046/1,000 request. API tốn $0.45/1,000 request.
  - Hòa vốn khi `300 + 0.046·N = 0.45·N` → N ≈ 743k request/ngày ≈ **8.6 req/s trung bình**.
  - Ở tải thiết kế (200 req/s trung bình, 17.28M req/ngày): tự host ≈ $792/ngày, API ≈ $7,776/ngày → tự host rẻ hơn ~10×.
  - API chỉ đáng dùng giai đoạn pilot (một phòng ban, < 8 req/s), hoặc làm đường tràn khi vượt quota GPU (failure mode #2).
- **Phương án đã cân nhắc nhưng loại:** chạy LLM trên L4 với model 4-bit. Mỗi L4 rẻ hơn nhưng throughput ước ~4 req/s → cần ~322 L4 ở peak, tốn hơn 65 H100 tính theo giờ, và TTFT kém hơn.
