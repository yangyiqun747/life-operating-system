"""
Evaluation Runner — Project Hope's automated quality measurement.

Public surface:
    EvaluationCase  — one dataset case
    EvaluationResult — one execution result
    Metric          — abstract metric interface
    MetricScore     — one metric's output
    load_dataset    — JSON → EvaluationCase[]
    EvaluationPipeline — orchestrate load → execute → evaluate → report
"""

from evaluation.runner.models import EvaluationCase, EvaluationResult
from evaluation.runner.loader import load_dataset
from evaluation.runner.pipeline import EvaluationPipeline
from evaluation.metrics.base import Metric, MetricScore

__all__ = [
    "EvaluationCase",
    "EvaluationResult",
    "Metric",
    "MetricScore",
    "load_dataset",
    "EvaluationPipeline",
]
