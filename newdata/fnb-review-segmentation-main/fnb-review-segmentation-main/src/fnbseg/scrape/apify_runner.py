"""Lớp mỏng quanh apify-client, để test có thể thay bằng runner giả."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Iterator, Protocol

log = logging.getLogger(__name__)

# Trường định danh cá nhân: yêu cầu Apify bỏ luôn ở phía server, không tải về máy.
PII_FIELDS = ["name", "reviewerUrl", "reviewerPhotoUrl", "reviewUrl"]


@dataclass
class RunResult:
    run_id: str
    status: str
    dataset_id: str
    items: Iterator[dict[str, Any]]
    cost_usd: float | None = None


class Runner(Protocol):
    def run(self, actor_id: str, run_input: dict[str, Any], *, max_charge_usd: float | None = None,
            omit_fields: list[str] | None = None) -> RunResult: ...

    def delete_dataset(self, dataset_id: str) -> None: ...


class ApifyRunner:
    def __init__(self, token: str | None = None):
        from apify_client import ApifyClient

        token = token or os.environ.get("APIFY_TOKEN", "").strip()
        if not token:
            raise SystemExit("Thiếu APIFY_TOKEN trong .env (xem .env.example). Dùng --dry-run để xem trước.")
        self._client = ApifyClient(token=token)

    def run(self, actor_id, run_input, *, max_charge_usd=None, omit_fields=None) -> RunResult:
        log.info("Gọi actor %s ...", actor_id)
        run = self._client.actor(actor_id).call(
            run_input=run_input,
            max_total_charge_usd=Decimal(str(max_charge_usd)) if max_charge_usd else None,
            logger=None,
        )
        if run is None:
            raise RuntimeError(f"Actor {actor_id} không trả về run")
        status = str(getattr(run.status, "value", run.status))
        if status != "SUCCEEDED":
            log.warning("Run %s kết thúc với trạng thái %s, vẫn lấy phần dữ liệu đã có.", run.id, status)
        items = self._client.dataset(run.default_dataset_id).iterate_items(omit=omit_fields or None)
        return RunResult(
            run_id=run.id,
            status=status,
            dataset_id=run.default_dataset_id,
            items=items,
            cost_usd=float(run.usage_total_usd) if run.usage_total_usd is not None else None,
        )

    def delete_dataset(self, dataset_id: str) -> None:
        self._client.dataset(dataset_id).delete()

    def remaining_usd(self) -> float:
        """Credit còn lại trong chu kỳ tháng hiện tại của tài khoản."""
        lim = self._client.user().limits()
        return float(lim.limits.max_monthly_usage_usd) - float(lim.current.monthly_usage_usd)


class BudgetExhausted(RuntimeError):
    pass


def tokens_from_env() -> list[tuple[str, str]]:
    """APIFY_TOKEN, APIFY_TOKEN2, APIFY_TOKEN_3, ... theo thứ tự tên biến."""
    found = [(k, v.strip()) for k, v in os.environ.items()
             if k.upper().startswith("APIFY_TOKEN") and v.strip()]
    return sorted(found, key=lambda kv: (len(kv[0]), kv[0]))


class TokenPool:
    """Nhiều token Apify: mỗi lần chạy dùng token đầu tiên còn đủ credit cho trần chi phí của lô."""

    def __init__(self, runners: list[tuple[str, Any]], margin_usd: float = 0.1):
        if not runners:
            raise SystemExit("Không có APIFY_TOKEN nào trong .env (xem .env.example).")
        self._runners = runners
        self._margin = margin_usd
        self._owner: dict[str, Any] = {}   # dataset_id -> runner (xóa dataset phải dùng đúng token)

    @classmethod
    def from_env(cls, margin_usd: float = 0.1) -> "TokenPool":
        return cls([(name, ApifyRunner(tok)) for name, tok in tokens_from_env()], margin_usd)

    def balances(self) -> dict[str, float]:
        return {name: round(r.remaining_usd(), 4) for name, r in self._runners}

    def total_remaining(self) -> float:
        return sum(max(0.0, v - self._margin) for v in self.balances().values())

    def max_single_remaining(self) -> float:
        return max(max(0.0, v - self._margin) for v in self.balances().values())

    def run(self, actor_id, run_input, *, max_charge_usd=None, omit_fields=None) -> RunResult:
        need = max_charge_usd or 0.0
        for name, runner in self._runners:
            left = runner.remaining_usd() - self._margin
            if left >= need:
                log.info("Dùng %s (còn ~$%.2f) cho lô trần $%.2f", name, left, need)
                result = runner.run(actor_id, run_input, max_charge_usd=max_charge_usd, omit_fields=omit_fields)
                self._owner[result.dataset_id] = runner
                return result
        raise BudgetExhausted(f"Không token nào còn đủ ${need:.2f} (số dư: {self.balances()})")

    def delete_dataset(self, dataset_id: str) -> None:
        self._owner.pop(dataset_id).delete_dataset(dataset_id)
