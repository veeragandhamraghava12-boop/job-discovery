"""Selects the search profile named by JOB_PROFILE (general, mobile or fde)."""
import importlib
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")

AVAILABLE = ("general", "mobile", "fde")
NAME = os.getenv("JOB_PROFILE", "general").strip().lower()
if NAME not in AVAILABLE:
    raise SystemExit(f"Unknown JOB_PROFILE {NAME!r}. Choose one of: {', '.join(AVAILABLE)}")

active = importlib.import_module(f"agent.profiles.{NAME}")
