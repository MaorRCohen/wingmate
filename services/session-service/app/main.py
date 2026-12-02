"""session-service: serves the UI and runs the conversation agent (skeleton only)."""

from wingmate_common import create_app

SERVICE_NAME = "session-service"

app = create_app(SERVICE_NAME)
