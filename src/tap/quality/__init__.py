"""Quality control and duplicate detection package."""

from tap.quality.duplicate_detector import DuplicateDetector
from tap.quality.quality_checker import QualityChecker, QualityReport
from tap.quality.similarity import similarity_ratio, uniqueness_percent

__all__ = [
    "DuplicateDetector",
    "QualityChecker",
    "QualityReport",
    "similarity_ratio",
    "uniqueness_percent",
]
