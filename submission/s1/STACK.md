# STACK · S1 (MSSV: 2A202603674)

## Chuỗi stack (máy của tôi)

Phần cứng → Driver → CUDA runtime → cuDNN → PyTorch → Python

| Tầng | Giá trị (lấy từ results/env.json) |
|---|---|
| GPU | NVIDIA GeForce RTX 5070 Ti Laptop GPU (compute capability 12.0 = sm_120) |
| Driver | 617.42 |
| CUDA runtime (torch) | 12.8 |
| cuDNN | 91900 (9.19.0) |
| PyTorch | 2.11.0+cu128 |
| Python | 3.12.10 |
| OS | Windows 11 |
| VRAM | 12227 MiB |

Chuỗi trên đọc từ dưới lên: Windows 11 chạy Python 3.12. Python gọi PyTorch 2.11 (wheel build cho CUDA 12.8). PyTorch dùng CUDA runtime 12.8 và cuDNN 9.19 để chạy kernel. Các lệnh này đi qua driver 617.42 xuống RTX 5070 Ti (sm_120).

## Câu hỏi 1: Wheel build cho CUDA mới hơn driver hỗ trợ thì lỗi gì, ở tầng nào?

Driver là tầng thấp nhất và quyết định phiên bản CUDA mới nhất mà máy chạy được. Wheel PyTorch mang theo CUDA runtime riêng. Nếu CUDA của wheel mới hơn mức driver hỗ trợ, lỗi xảy ra ở tầng driver/runtime khi PyTorch lần đầu truy cập GPU. Khi đó `torch.cuda.is_available()` trả về `False` và thường kèm cảnh báo.

Máy tôi không gặp lỗi này. Driver 617.42 hỗ trợ CUDA 13.4 claude check driver trên trang và tôi tải, còn wheel dùng CUDA 12.8, nên wheel cũ hơn driver.

## Câu hỏi 2: Image chỉ build cho sm_90 chạy trên GPU của tôi (sm_120) thì sao?

sm_90 là kiến trúc của H100. GPU của tôi là sm_120. Mã GPU đã biên dịch (cubin) gắn với một kiến trúc, nên cubin sm_90 không chạy được trên sm_120. Nếu image không có mã nào phù hợp, lần khởi chạy kernel sẽ báo `no kernel image is available for execution on the device`. 
Nếu image có kèm PTX, driver có thể biên dịch lại PTX cho sm_120 khi chạy, nên vẫn chạy được nhưng lần đầu sẽ chậm.

Build torch của tôi có `sm_120` trong danh sách kiến trúc hỗ trợ (`torch.cuda.get_arch_list()`), nên kernel chạy native và không phải JIT.

## Bằng chứng

- `results/env.json`
- Output của `python -c "import torch; print(torch.cuda.get_arch_list())"`