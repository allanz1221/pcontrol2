"""
Entry point for Vercel deployment.
WebSockets NO funcionan en Vercel (plan gratuito).
Solo sirve API REST + Dashboard web.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import os

# Deshabilitar WebSockets en Vercel
os.environ["VERCEL_DEPLOY"] = "1"

from app.main import app
