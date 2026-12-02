
import logging
from typing import Callable

from backend.core.events import CadenceEvent
from backend.storage.database import save_event, save_diagnosis
from backend.analyzers.rule_analyzer import RuleBasedAnalyzer
from backend.diagnostics.prompt_builder import build_diagnostic_prompt
from backend.diagnostics.response_parser import parse_agy_response
from backend.analyzers.rule_manager import RuleManager

logger = logging.getLogger(__name__)


class EventProcessor:
    """Central distribution point for Cadence monitoring events."""

    def __init__(self, agy_bridge=None):
        self._handlers: list[Callable[[CadenceEvent], None]] = []

        self.analyzer = RuleBasedAnalyzer()
        self.rule_manager = RuleManager()
        self.agy_bridge = agy_bridge

        self.register_handler(save_event)
        self.register_handler(self._analyze_and_save)
     

    def register_handler(
        self,
        handler: Callable[[CadenceEvent], None]
    ) -> None:
        """Register a function that receives published events."""

        if handler not in self._handlers:
            self._handlers.append(handler)

    def _analyze_and_save(self, event: CadenceEvent) -> None:
        """Run Python analysis and selectively escalate to AGY."""

        result = self.analyzer.analyze(event)

        # Always preserve the Python diagnosis.
        save_diagnosis(result, engine="python")

        if not result.requires_ai:
            return

        logger.warning(
            "Event %s requires AI diagnosis.",
            event.event_id
        )

        # AGY is optional and must be explicitly injected.
        if self.agy_bridge is None:
            logger.info("AGY bridge is not enabled.")
            return

        try:
            prompt = build_diagnostic_prompt(event)

            response = self.agy_bridge.diagnose(prompt)

            if response.get("status") != "SUCCESS":
                raise RuntimeError("AGY diagnosis was unsuccessful.")

            diagnosis = parse_agy_response(response["response"])

            save_diagnosis(
                diagnosis,
                engine="agy",
                event_id=event.event_id,
                details={
                    "missing_information": diagnosis.missing_information,
                    "suggested_rule": diagnosis.suggested_rule
                }
            )

            logger.info(
                "AGY diagnosis stored for event %s.",
                event.event_id
            )

            # Process an AI-generated rule suggestion.
            if diagnosis.suggested_rule is not None:
                try:
                    rule_result = self.rule_manager.add_suggested_rule(
                        diagnosis.suggested_rule
                    )

                    logger.info(
                        "AGY rule suggestion processed: %s",
                        rule_result
                    )

                except ValueError:
                    logger.exception(
                        "Invalid AGY rule suggestion for event %s.",
                        event.event_id
                    )

        except Exception:
            # AGY failure must not erase the Python diagnosis.
            logger.exception(
                "AGY diagnosis failed for event %s.",
                event.event_id
            )

    def publish(self, event: CadenceEvent) -> int:
        """Distribute events while isolating handler failures."""

        logger.info(
            "Publishing %s event from %s",
            event.severity,
            event.source
        )

        successful_handlers = 0

        for handler in self._handlers:
            try:
                handler(event)
                successful_handlers += 1

            except Exception:
                logger.exception(
                    "Handler %s failed for event %s",
                    handler.__name__,
                    event.event_id
                )

        return successful_handlers
