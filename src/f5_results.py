"""Shared names and bundled evidence for the F5 comparisons."""

import json
from pathlib import Path
from typing import Any

FOLDER = Path('reports/f5')
LIVE_MODEL = 'daily_xgb_weather'
LABELS = {
    'latest_weekly_blend': 'Recent + weekly blend',
    LIVE_MODEL: 'Daily weather XGBoost',
    'hourly_xgb_matched': 'Hourly weather XGBoost',
    'temporal_convolution': 'Temporal CNN',
    'bidirectional_gru': 'Bidirectional GRU',
    'hourly_transformer': 'Hourly Transformer',
    'cnn_daily_blend': 'CNN + daily XGBoost',
}


def load_summary(root: Path) -> dict[str, Any]:
    return json.loads((root / FOLDER / 'summary.json').read_text())
