# <Tên ứng dụng của bạn>

> Các con số ở đây phải khớp với [design.yaml](design.yaml). Manifest nằm trong [manifests/](manifests/).

**Bằng chứng của mình dùng trong bài** (copy từ kết quả đo, không sửa):

| Nguồn | Con số | File |
|---|---|---|
| S1 | Throughput inference 11,828 img/s (batch 64), p95 2.9 ms | [results/s1.json](../../results/s1.json) |
| S1 | Cold start 13.5 s | [results/s1.json](../../results/s1.json) |
| S2 | Amdahl W1 processes: s ≈ 0.23, speed-up 3.04× ở 8 process | [FINDINGS.md](../s2/FINDINGS.md) |
| S2 | p95 chờ: policy queue 5 s so với policy cpu 96 s | [results/s2.json](../../results/s2.json) |

## 1. Ứng dụng và tải

- Ai dùng, dùng để làm gì:
- Đường đi của một request (các bước):
- λ peak (req/s): · peak/trung bình: · SLO p95:
- Vì sao tin giả định này (nguồn):
- Nếu giả định sai (ví dụ tải gấp 3) thì sao:

## 2. Nút thắt nằm ở đâu, và bạn biết bằng cách nào

| Bước | GPU / CPU / IO-bound | Bằng chứng (số từ S1/S2) |
|---|---|---|
| | | |
| | | |

## 3. Sizing

Công thức: `replicas = ⌈λ·share / (X·ρ)⌉` · `L = λW` · headroom `λ·T_cold`

| Tầng | λ·share | X (rps/replica) | ρ | replicas peak | replicas min | W (s) | L = λW | T_cold (s) | λ·T_cold |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |
| | | | | | | | | | |

- Cách tính X cho tầng GPU từ số S1:
- Headroom λ·T_cold nghĩa là gì với hệ thống này:
- (Nếu có LLM) VRAM = weights + KV cache:

## 4. Kiến trúc (vẽ đi)

```mermaid
flowchart LR
  user[Người dùng] --> tier1[Tầng 1] --> tier2[Tầng 2]
```

| Tầng | Loại (Deployment / InferenceService / Job / serverless) | Scale theo tín hiệu | Vì sao không dùng CPU (nếu không) |
|---|---|---|---|
| | | | |
| | | | |

## 5. GPU: loại nào, bao nhiêu, chia sẻ thế nào

- Loại GPU và lý do:
- Số lượng (min / peak):
- Dedicated / time-slicing / MPS / MIG, vì sao:
- Có nhiều team dùng chung không, quota (Kueue):

## 6. Manifest (đặt trong manifests/)

| File | Resource | Ghi chú (GPU, readinessProbe, autoscale) |
|---|---|---|
| | | |
| | | |

## 7. Khi nó hỏng

| # | Tình huống (riêng của app này) | Phát hiện bằng metric nào | Phản ứng |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |

## 8. Chi phí và một phương án rẻ hơn

| | Giá trị | Cách tính |
|---|---|---|
| Giá GPU-giờ (USD) | | |
| GPU-giờ/ngày tối thiểu | | |
| GPU-giờ/ngày peak | | |
| USD / 1,000 request | | |

- Phương án rẻ hơn:
- Cái giá phải trả:
- Điểm hòa vốn giữa hai phương án:
