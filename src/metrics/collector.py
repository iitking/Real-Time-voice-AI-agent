"""Metrics collector aggregating global call latency, TTFA percentiles, and Prometheus exporter.
"""

import numpy as np
from src.metrics.latency import TurnLatencyMetrics


class MetricsCollector:
    """Aggregates latency distributions across turns and formats Prometheus metrics."""

    def __init__(self):
        self.ttfa_records: list[float] = []
        self.stt_records: list[float] = []
        self.llm_ttft_records: list[float] = []
        self.tts_ttfb_records: list[float] = []
        self.total_sessions: int = 0
        self.total_turns: int = 0
        self.total_interruptions: int = 0

    def record_turn(self, metrics: TurnLatencyMetrics):
        """Record completed turn metrics."""
        self.total_turns += 1
        if metrics.ttfa_ms > 0:
            self.ttfa_records.append(metrics.ttfa_ms)
        if metrics.stt_latency_ms > 0:
            self.stt_records.append(metrics.stt_latency_ms)
        if metrics.llm_ttft_ms > 0:
            self.llm_ttft_records.append(metrics.llm_ttft_ms)
        if metrics.tts_ttfb_ms > 0:
            self.tts_ttfb_records.append(metrics.tts_ttfb_ms)

    def record_interruption(self):
        self.total_interruptions += 1

    def record_session(self):
        self.total_sessions += 1

    def get_summary(self) -> dict:
        """Calculate p50, p90, p95, mean latency statistics."""
        def calc_stats(values: list[float]) -> dict:
            if not values:
                return {"p50": 0.0, "p90": 0.0, "p95": 0.0, "mean": 0.0, "count": 0}
            arr = np.array(values)
            return {
                "p50": round(float(np.percentile(arr, 50)), 1),
                "p90": round(float(np.percentile(arr, 90)), 1),
                "p95": round(float(np.percentile(arr, 95)), 1),
                "mean": round(float(np.mean(arr)), 1),
                "count": len(values)
            }

        return {
            "total_sessions": self.total_sessions,
            "total_turns": self.total_turns,
            "total_interruptions": self.total_interruptions,
            "ttfa_ms": calc_stats(self.ttfa_records),
            "stt_ms": calc_stats(self.stt_records),
            "llm_ttft_ms": calc_stats(self.llm_ttft_records),
            "tts_ttfb_ms": calc_stats(self.tts_ttfb_records),
        }

    def generate_prometheus_metrics(self) -> str:
        """Export in Prometheus text exposition format."""
        summary = self.get_summary()
        lines = [
            "# HELP voice_agent_sessions_total Total number of voice sessions started",
            "# TYPE voice_agent_sessions_total counter",
            f"voice_agent_sessions_total {self.total_sessions}",
            "",
            "# HELP voice_agent_turns_total Total number of conversation turns",
            "# TYPE voice_agent_turns_total counter",
            f"voice_agent_turns_total {self.total_turns}",
            "",
            "# HELP voice_agent_interruptions_total Total barge-in interruptions",
            "# TYPE voice_agent_interruptions_total counter",
            f"voice_agent_interruptions_total {self.total_interruptions}",
            "",
            "# HELP voice_agent_ttfa_milliseconds Time to first audio p50 and p95",
            "# TYPE voice_agent_ttfa_milliseconds gauge",
            f'voice_agent_ttfa_milliseconds{{quantile="0.5"}} {summary["ttfa_ms"]["p50"]}',
            f'voice_agent_ttfa_milliseconds{{quantile="0.95"}} {summary["ttfa_ms"]["p95"]}',
            f'voice_agent_ttfa_milliseconds{{quantile="mean"}} {summary["ttfa_ms"]["mean"]}',
        ]
        return "\n".join(lines) + "\n"


# Global collector instance
metrics_collector = MetricsCollector()

# Prometheus histogram buckets
