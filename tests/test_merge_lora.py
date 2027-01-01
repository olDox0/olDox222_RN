"""merge_lora: o GGUF guarda os pesos como [saida, entrada], igual ao PyTorch."""
import json
import struct

import numpy as np
import pytest

gguf = pytest.importorskip("gguf")

from engine.training.merge import merge_lora

PESOS = {"attn_q": (8, 8), "attn_k": (4, 8), "attn_v": (4, 8), "attn_output": (8, 8)}
PROJ = {"attn_q": "q_proj", "attn_k": "k_proj", "attn_v": "v_proj", "attn_output": "o_proj"}


def _gguf(path, dtype):
    w = gguf.GGUFWriter(str(path), "qwen2")
    for nome, forma in PESOS.items():
        w.add_tensor(f"blk.0.{nome}.weight", np.ones(forma, dtype=dtype))
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()


def _adapter(pasta, rank=2):
    pasta.mkdir()
    rng = np.random.default_rng(0)
    tensores = {}
    for nome, (saida, entrada) in PESOS.items():
        chave = f"base_model.model.model.layers.0.self_attn.{PROJ[nome]}"
        tensores[f"{chave}.lora_A.weight"] = rng.random((rank, entrada), dtype=np.float32)
        tensores[f"{chave}.lora_B.weight"] = rng.random((saida, rank), dtype=np.float32)
    header, dados = {}, b""
    for k, v in tensores.items():
        header[k] = {"dtype": "F32", "shape": list(v.shape), "data_offsets": [len(dados), len(dados) + v.nbytes]}
        dados += v.tobytes()
    h = json.dumps(header).encode()
    (pasta / "adapter_model.safetensors").write_bytes(struct.pack("<Q", len(h)) + h + dados)
    (pasta / "adapter_config.json").write_text(json.dumps({"r": rank, "lora_alpha": rank}))
    return tensores


def _ler(path):
    return {t.name: np.array(t.data, dtype=np.float32) for t in gguf.GGUFReader(str(path)).tensors}


@pytest.mark.parametrize("dtype", [np.float16, np.float32])
def test_delta_somado_sem_transpor(tmp_path, dtype):
    _gguf(tmp_path / "base.gguf", dtype)
    lora = _adapter(tmp_path / "ad")
    r = merge_lora(tmp_path / "base.gguf", tmp_path / "ad", tmp_path / "out.gguf")
    assert r.success and r.fused_tensors == 4, r.errors
    saida = _ler(tmp_path / "out.gguf")
    for nome in PESOS:
        chave = f"base_model.model.model.layers.0.self_attn.{PROJ[nome]}"
        esperado = 1.0 + lora[f"{chave}.lora_B.weight"] @ lora[f"{chave}.lora_A.weight"]
        np.testing.assert_allclose(saida[f"blk.0.{nome}.weight"], esperado, rtol=2e-3, err_msg=nome)


def test_nada_fundido_e_erro(tmp_path):
    _gguf(tmp_path / "base.gguf", np.float16)
    _adapter(tmp_path / "ad")
    (tmp_path / "ad" / "adapter_model.safetensors").write_bytes(struct.pack("<Q", 2) + b"{}")
    r = merge_lora(tmp_path / "base.gguf", tmp_path / "ad", tmp_path / "out.gguf")
    assert not r.success
    assert not (tmp_path / "out.gguf").exists()
