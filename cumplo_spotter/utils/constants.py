"""Environment-backed constants for cumplo-spotter."""

import os

from dotenv import load_dotenv

load_dotenv()

# Basics
LOG_FORMAT = "\n%(levelname)s: %(message)s"
IS_TESTING = bool(os.getenv("IS_TESTING"))

# Cumplo
CUMPLO_API_URL = os.getenv("CUMPLO_API_URL", "https://bff-global-app-prd-env.cumplo.cl/inversionistas")

# How the service identifies itself to Cumplo. The key is only known by them and by us
CUMPLO_CLIENT_NAME = "cumplo-alerts"
CUMPLO_CLIENT_KEY = os.getenv("CUMPLO_CLIENT_KEY", "")

# Service that orders automatically. Without it, everything is alerted
INVESTOR_URL = os.getenv("INVESTOR_URL", "")
