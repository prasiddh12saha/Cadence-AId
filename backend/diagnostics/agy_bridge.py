
import json
import subprocess
import logging

logger = logging.getLogger(__name__)


class AGYBridge:
    """Communicates with AGY CLI from the Python backend."""

    def __init__(self, timeout=300):
        self.timeout = timeout

    def diagnose(self, prompt):
        """Send a diagnostic prompt to AGY and return its response."""

        command = [
            "agy",
            "--print",
            prompt,
            "--output-format",
            "json"
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False
            )

            if result.returncode != 0:
                logger.error("AGY CLI failed: %s", result.stderr)
                raise RuntimeError("AGY execution failed")

            response_data = json.loads(result.stdout)

            if response_data.get("status") != "SUCCESS":
                raise RuntimeError(
                    f"AGY returned status: {response_data.get('status')}"
                )

            return response_data

        except subprocess.TimeoutExpired as error:
            logger.error("AGY execution timed out.")
            raise RuntimeError("AGY diagnosis timed out.") from error

        except json.JSONDecodeError as error:
            logger.error("Invalid JSON returned by AGY.")
            raise RuntimeError("AGY returned invalid JSON.") from error
