"""
Constants for the Trend Metric module.
"""

from __future__ import annotations

from enum import Enum


class MetricKey(str, Enum):
    """Keys for the various metrics computed on a weekly basis."""

    STANDUP_COMPLETION_RATE = "standup_completion_rate"
    REVIEW_ITERATIONS_PER_MR = "review_iterations_per_mr"
    ACTIVITY_VOLUME = "activity_volume"
    WORKLOG_SELF_APPROVAL_TIMELINESS = "worklog_self_approval_timeliness"


class TrendDirection(str, Enum):
    """Trend direction signals based on historical rolling average."""

    IMPROVING = "IMPROVING"
    FLAT = "FLAT"
    DECLINING = "DECLINING"
    UNKNOWN = "UNKNOWN"


# Threshold for trend direction (percentage points or raw value depending on the metric)
# Proposed 5% threshold
TREND_THRESHOLD_PERCENTAGE = 5.0
