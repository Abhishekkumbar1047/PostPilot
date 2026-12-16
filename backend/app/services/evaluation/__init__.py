"""Stage 10 model evaluation, metric computation, benchmarking & comparison package."""

from app.services.evaluation.comparison_service import ComparisonService
from app.services.evaluation.dataset_service import EvaluationDatasetService
from app.services.evaluation.evaluation_runner import EvaluationRunnerService
from app.services.evaluation.human_review import HumanReviewService
from app.services.evaluation.metric_registry import (
    MetricResult,
    compute_corpus_diversity,
    evaluate_single_output_metrics,
    inspect_evaluation_capabilities,
)

__all__ = [
    "ComparisonService",
    "EvaluationDatasetService",
    "EvaluationRunnerService",
    "HumanReviewService",
    "MetricResult",
    "compute_corpus_diversity",
    "evaluate_single_output_metrics",
    "inspect_evaluation_capabilities",
]
