"""Fixed CPU sequence models for next-day price and exported-solar curves."""

from collections.abc import Callable
from threading import Lock

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import torch
from torch import nn
from torch.nn import functional as F

from src.hourly_forecast_blocks import HourlyBlocks

SEED = 2025
WIDTH = 16
DILATIONS = (1, 2, 4)
GRU_HIDDEN_PER_DIRECTION = WIDTH // 2
ATTENTION_HEADS = 2
ATTENTION_MLP = 32
EPOCHS = 25
BATCH_DAYS = 32
LEARNING_RATE = 0.002
WEIGHT_DECAY = 0.01
CAPTURE_WEIGHT = 0.5
_INITIALIZE = Lock()


class TemporalConvolution(nn.Module):
    def __init__(self, n_features: int):
        super().__init__()
        self.stem = nn.Conv1d(n_features, WIDTH, 1)
        self.layers = nn.ModuleList(
            nn.Conv1d(WIDTH, WIDTH, 3, padding=dilation, dilation=dilation)
            for dilation in DILATIONS
        )
        self.head = nn.Conv1d(WIDTH, 2, 1)

    def forward(self, features: torch.Tensor, valid: torch.Tensor) -> torch.Tensor:
        mask = valid[:, None, :]
        x = features.transpose(1, 2).masked_fill(~mask, 0)
        hidden = F.gelu(self.stem(x)) * mask
        for layer in self.layers:
            hidden = (hidden + F.gelu(layer(hidden))) * mask
        return self.head(hidden).transpose(1, 2) * valid[..., None]


class BidirectionalGRU(nn.Module):
    def __init__(self, n_features: int):
        super().__init__()
        self.gru = nn.GRU(n_features, GRU_HIDDEN_PER_DIRECTION, batch_first=True, bidirectional=True)
        self.head = nn.Linear(WIDTH, 2)

    def forward(self, features: torch.Tensor, valid: torch.Tensor) -> torch.Tensor:
        packed = nn.utils.rnn.pack_padded_sequence(features, valid.sum(dim=1).cpu(), batch_first=True,
                                                  enforce_sorted=False)
        hidden, _ = self.gru(packed)
        curve, _ = nn.utils.rnn.pad_packed_sequence(hidden, batch_first=True, total_length=features.shape[1])
        return self.head(curve) * valid[..., None]


class HourlyTransformer(nn.Module):
    def __init__(self, n_features: int):
        super().__init__()
        self.stem = nn.Linear(n_features, WIDTH)
        self.encoder = nn.TransformerEncoderLayer(WIDTH, nhead=ATTENTION_HEADS, dim_feedforward=ATTENTION_MLP,
                                                  dropout=0.0, activation='gelu', batch_first=True)
        self.head = nn.Linear(WIDTH, 2)

    def forward(self, features: torch.Tensor, valid: torch.Tensor) -> torch.Tensor:
        x = self.stem(features.masked_fill(~valid[..., None], 0.0))
        hidden = self.encoder(x, src_key_padding_mask=~valid)
        return self.head(hidden) * valid[..., None]


ARCHITECTURES = {'cnn': TemporalConvolution, 'gru': BidirectionalGRU, 'transformer': HourlyTransformer}


def fit_neural(
    blocks: HourlyBlocks, train: np.ndarray, test: np.ndarray, architecture: str = 'cnn', *,
    on_epoch: Callable[[int, np.ndarray, np.ndarray], None] | None = None,
) -> np.ndarray:
    train_valid = blocks.valid_hours[train]
    test_valid = blocks.valid_hours[test]
    train_values, test_values = blocks.inputs[train], blocks.inputs[test]
    prep = make_pipeline(SimpleImputer(strategy='median', keep_empty_features=True), StandardScaler())
    prep.fit(train_values[train_valid])
    train_x = np.zeros_like(train_values, dtype=np.float32)
    test_x = np.zeros_like(test_values, dtype=np.float32)
    train_x[train_valid] = prep.transform(train_values[train_valid])
    test_x[test_valid] = prep.transform(test_values[test_valid])

    observed = blocks.outcomes[train]
    scale = StandardScaler().fit(observed[train_valid])
    raw = np.where(train_valid[..., None], observed, 0.0)
    actual_capture = (raw[..., 0] * raw[..., 1]).sum(axis=1) / raw[..., 1].sum(axis=1)
    capture_scale = max(float(actual_capture.std()), 1.0)
    normalized = np.zeros_like(train_x[..., :2])
    normalized[train_valid] = scale.transform(observed[train_valid])
    inputs = torch.from_numpy(train_x)
    valid = torch.from_numpy(train_valid)
    night = torch.from_numpy(blocks.known_night[train])
    targets = torch.from_numpy(normalized)
    center = torch.as_tensor(scale.mean_, dtype=torch.float32)
    spread = torch.as_tensor(scale.scale_, dtype=torch.float32)
    daily = torch.as_tensor(actual_capture, dtype=torch.float32)

    generator = torch.Generator().manual_seed(SEED)
    with _INITIALIZE, torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(SEED)
        model = ARCHITECTURES[architecture](inputs.shape[2])
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    test_inputs, test_mask = torch.from_numpy(test_x), torch.from_numpy(test_valid)

    def predict(x, mask):
        with torch.inference_mode():
            return (model(x, mask) * spread + center).numpy()

    for epoch in range(1, EPOCHS + 1):
        for batch in torch.randperm(len(train), generator=generator).split(BATCH_DAYS):
            mask = valid[batch]
            prediction = model(inputs[batch], mask)
            hourly_loss = F.smooth_l1_loss(prediction[mask], targets[batch][mask])
            components = prediction * spread + center
            prices = components[..., 0]
            exports = components[..., 1].clamp_min(0).masked_fill(~mask | night[batch], 0)
            capture = (prices * exports).sum(dim=1) / exports.sum(dim=1).clamp_min(1e-6)
            daily_loss = F.smooth_l1_loss((capture - daily[batch]) / capture_scale, torch.zeros_like(capture))
            optimizer.zero_grad()
            (hourly_loss + CAPTURE_WEIGHT * daily_loss).backward()
            optimizer.step()
        if on_epoch is not None:
            model.eval()
            on_epoch(epoch, predict(inputs, valid), predict(test_inputs, test_mask))
            model.train()

    model.eval()
    return predict(test_inputs, test_mask)
