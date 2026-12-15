"""MLX 的低秩矩阵为 [in,r] 和 [r,out]，转为 llama.cpp 适配器行布局。"""
from safetensors.numpy import load_file
import numpy as np
import gguf
w=gguf.GGUFWriter('output/lab2-lora.gguf','qwen35')
w.add_type('adapter')
w.add_string('adapter.type','lora')
w.add_float32('adapter.lora.alpha',32.0)
keys={'o_proj':'attn_output','down_proj':'ffn_down','gate_proj':'ffn_gate','up_proj':'ffn_up'}
for name,tensor in load_file('output/adapter.safetensors').items():
    i,kind,part,side=name.split('.')[-4:]
    w.add_tensor(f'blk.{i}.{keys[part]}.weight.{side}',np.ascontiguousarray(tensor.T,dtype=np.float16))
w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
