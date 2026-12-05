import torch

from dndllm.trial_run.model import PRESETS, TinyLM, lm_loss


def test_presets_exist_and_cpu_is_smaller():
    assert {"gpu", "cpu"} <= set(PRESETS)
    assert PRESETS["cpu"].d_model < PRESETS["gpu"].d_model
    assert PRESETS["cpu"].n_layers < PRESETS["gpu"].n_layers


def test_forward_returns_logits_per_position():
    cfg = PRESETS["cpu"]
    model = TinyLM(vocab_size=70, cfg=cfg)
    ids = torch.randint(0, 70, (3, cfg.context))
    logits = model(ids)
    assert logits.shape == (3, cfg.context, 70)


def test_loss_and_backward():
    cfg = PRESETS["cpu"]
    model = TinyLM(vocab_size=70, cfg=cfg)
    ids = torch.randint(0, 70, (2, cfg.context))
    targets = torch.randint(0, 70, (2, cfg.context))
    loss = lm_loss(model(ids), targets)
    loss.backward()
    assert loss.ndim == 0
    assert all(p.grad is not None for p in model.parameters() if p.requires_grad)


def test_model_is_causal():
    torch.manual_seed(0)
    cfg = PRESETS["cpu"]
    model = TinyLM(vocab_size=70, cfg=cfg).eval()
    ids = torch.randint(0, 70, (1, cfg.context))
    changed = ids.clone()
    changed[0, -1] = (ids[0, -1] + 1) % 70
    with torch.no_grad():
        a, b = model(ids), model(changed)
    assert torch.allclose(a[0, :-1], b[0, :-1], atol=1e-5)


def test_gpu_preset_is_about_ten_million_params():
    model = TinyLM(vocab_size=74, cfg=PRESETS["gpu"])
    n = sum(p.numel() for p in model.parameters())
    assert 5_000_000 < n < 20_000_000
