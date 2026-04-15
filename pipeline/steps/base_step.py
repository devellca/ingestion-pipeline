"""
Abstract base class for all pipeline steps.

Every step receives a PipelineContext, mutates it in-place, and
returns it for chaining.  Steps are expected to be stateless beyond
the configuration injected at construction time.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from utils.logger import logger

if TYPE_CHECKING:
    from models.chunk import PipelineContext


class BaseStep(ABC):
    """
    Abstract pipeline step.

    Subclasses must implement :meth:`_run`.

    The public :meth:`execute` wrapper handles timing, logging, and
    top-level error capture so individual steps stay focused on logic.
    """

    #: Override in subclasses to give the step a display name.
    step_name: str = "UnnamedStep"

    def execute(self, context: "PipelineContext") -> "PipelineContext":
        """
        Execute the step and return the (mutated) context.

        Catches all exceptions, logs them, and records the error in the
        context so the pipeline can continue processing other sources.
        """
        logger.info(f"[{self.step_name}] Starting – source_id={context.source.source_id}")
        start = time.perf_counter()

        try:
            self._run(context)
            elapsed = time.perf_counter() - start
            logger.success(
                f"[{self.step_name}] Completed in {elapsed:.2f}s – "
                f"source_id={context.source.source_id}"
            )
            context.add_step_log(
                self.step_name,
                {"status": "ok", "elapsed_s": round(elapsed, 3)},
            )
        except Exception as exc:  # noqa: BLE001
            elapsed = time.perf_counter() - start
            logger.exception(
                f"[{self.step_name}] Failed after {elapsed:.2f}s – "
                f"source_id={context.source.source_id}: {exc}"
            )
            context.add_error(self.step_name, str(exc))
            context.add_step_log(
                self.step_name,
                {"status": "error", "elapsed_s": round(elapsed, 3), "error": str(exc)},
            )

        return context

    @abstractmethod
    def _run(self, context: "PipelineContext") -> None:
        """
        Core step logic.  Mutate *context* in-place; do not return a value.
        Raise any exception on failure – :meth:`execute` will catch it.
        """
