"""One recursive student-learning round with injectable training and evaluation."""
from dataclasses import dataclass
from math import isfinite
from time import time_ns
from types import MappingProxyType
from typing import Callable, Generic, Mapping, TypeVar

Policy = TypeVar("Policy")
Records = TypeVar("Records")
Verified = TypeVar("Verified")


@dataclass(frozen=True)
class RoundResult(Generic[Policy]):
    number: int
    parent: Policy
    candidate: Policy
    metrics: Mapping[str, float]
    promoted: bool

    @property
    def next_parent(self) -> Policy:
        return self.candidate if self.promoted else self.parent


def run_round(number: int, parent: Policy, *,
              collect: Callable[[Policy, int], Records],
              replay: Callable[[Records], Verified],
              train: Callable[[Policy, Verified], Policy],
              evaluate: Callable[[Policy, Policy], Mapping[str, float]],
              promote: Callable[[Mapping[str, float]], bool],
              report: Callable[[RoundResult[Policy]], None] | None = None) -> RoundResult[Policy]:
    """Use immutable checkpoint references. train must preserve the parent."""
    if type(number) is not int or number < 1:
        raise ValueError("Round numbering starts at 1")
    verified = replay(collect(parent, number))
    candidate = train(parent, verified)
    metrics = MappingProxyType({k: float(v) for k, v in evaluate(parent, candidate).items()})
    if not metrics or not all(map(isfinite, metrics.values())) or "promoted" in metrics:
        raise ValueError("Supply finite evaluation metrics and reserve 'promoted' for the gate")
    result = RoundResult(number, parent, candidate, metrics, bool(promote(metrics)))
    if report is not None:
        report(result)
    return result


class MLflowRounds:
    """Log round-indexed curves to one existing MLflow run per learner lineage."""

    def __init__(self, run_id: str, tracking_uri: str | None = None):
        from mlflow.tracking import MlflowClient
        self.client = MlflowClient(tracking_uri=tracking_uri)
        self.run_id = run_id

    def __call__(self, result: RoundResult) -> None:
        from mlflow.entities import Metric
        values = dict(result.metrics, promoted=float(result.promoted))
        timestamp = time_ns() // 1_000_000
        points = [Metric(key, value, timestamp, result.number) for key, value in values.items()]
        self.client.log_batch(self.run_id, metrics=points)
