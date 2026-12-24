"""Unit tests must never connect to an operator's hosted database."""
import os

os.environ.update(TWIGGY_HOSTED="0", VERCEL="0", DATABASE_URL="")
