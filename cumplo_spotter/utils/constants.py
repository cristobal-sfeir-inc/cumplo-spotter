"""Environment-backed constants for cumplo-spotter."""

import os

from dotenv import load_dotenv

load_dotenv()

# Basics
LOG_FORMAT = "\n%(levelname)s: %(message)s"
IS_TESTING = bool(os.getenv("IS_TESTING"))

# Cumplo
CUMPLO_API_URL = os.getenv("CUMPLO_API_URL", "https://bff-global-app-prd-env.cumplo.cl/inversionistas")
