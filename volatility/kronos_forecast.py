"""
Kronos volatility forecast.
Loads model ONCE at startup (singleton).
Falls back to simple historical volatility comparison if model unavailable.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from typing import Literal
from pathlib import Path

_KRONOS_PREDICTOR = None  # module-level singleton


def get_volatility_regime(ohlcv_df) -> Literal["HIGH", "NORMAL", "LOW"]:
    """
    Predict volatility regime for the next trading session.

    HIGH   → directional trades only (ORB, momentum)
    NORMAL → quality-momentum factor trades
    LOW    → options premium selling OK

    Falls back to historical vol comparison if Kronos unavailable.
    """
    global _KRONOS_PREDICTOR

    if _KRONOS_PREDICTOR is None:
        _KRONOS_PREDICTOR = _try_load_kronos()

    if _KRONOS_PREDICTOR is not None:
        return _kronos_predict(ohlcv_df)

    return _hv_fallback_regime(ohlcv_df)


def _try_load_kronos():
    """Attempt to load Kronos model. Returns predictor or None."""
    model_dir = Path(__file__).parent / "kronos-model"
    tokenizer_dir = Path(__file__).parent / "kronos-tokenizer"

    if not model_dir.exists() or not tokenizer_dir.exists():
        print("[vol] Kronos model not found — using HV fallback. "
              "Run: python -c \"from huggingface_hub import snapshot_download; "
              "snapshot_download('NeoQuasar/Kronos-small', local_dir='volatility/kronos-model')\"")
        return None

    try:
        import torch
        from transformers import AutoModel
        # Kronos uses its own classes — import from the cloned model
        sys.path.insert(0, str(model_dir))
        from model import KronosPredictor, Kronos, KronosTokenizer

        tokenizer = KronosTokenizer.from_pretrained(str(tokenizer_dir))
        model     = Kronos.from_pretrained(str(model_dir))
        predictor = KronosPredictor(model, tokenizer, max_context=512)
        print("[vol] Kronos model loaded successfully.")
        return predictor
    except Exception as e:
        print(f"[vol] Kronos load failed ({e}) — using HV fallback.")
        return None


def _kronos_predict(ohlcv_df) -> Literal["HIGH", "NORMAL", "LOW"]:
    """Run Kronos prediction and classify regime."""
    try:
        context = ohlcv_df.tail(512)
        forecast = _KRONOS_PREDICTOR.predict(context)
        pred_vol = forecast["volatility_mean"]
        hist_vol = _calc_annualised_hv(ohlcv_df, 20)

        if pred_vol > hist_vol * 1.3:
            return "HIGH"
        elif pred_vol < hist_vol * 0.8:
            return "LOW"
        return "NORMAL"
    except Exception as e:
        print(f"[vol] Kronos predict failed ({e}) — using HV fallback.")
        return _hv_fallback_regime(ohlcv_df)


def _hv_fallback_regime(ohlcv_df) -> Literal["HIGH", "NORMAL", "LOW"]:
    """
    Simple historical volatility regime detection.
    Compares 5-day HV to 20-day HV.
    """
    try:
        hv_5  = _calc_annualised_hv(ohlcv_df, 5)
        hv_20 = _calc_annualised_hv(ohlcv_df, 20)

        ratio = hv_5 / hv_20 if hv_20 > 0 else 1.0

        if ratio > 1.3:
            return "HIGH"
        elif ratio < 0.7:
            return "LOW"
        return "NORMAL"
    except Exception:
        return "NORMAL"  # safe default


def _calc_annualised_hv(df, period: int) -> float:
    """Calculate annualised historical volatility."""
    import numpy as np
    returns = df["close"].pct_change().dropna()
    if len(returns) < period:
        return 0.15
    return float(returns.tail(period).std() * np.sqrt(252))
