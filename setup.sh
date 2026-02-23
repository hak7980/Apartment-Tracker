#!/usr/bin/env bash
# =========================================================
# NYC Apartment Tracker – one-time setup script
# =========================================================
set -e

echo "=== NYC Apartment Tracker Setup ==="

# Python 3.9+ required
if ! command -v python3 &>/dev/null; then
  echo "ERROR: python3 not found. Please install Python 3.9+."
  exit 1
fi

PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "Python version: $PYTHON_VERSION"

# Create virtual environment
echo ""
echo "[1/4] Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install Python dependencies
echo ""
echo "[2/4] Installing Python dependencies..."
pip install --quiet --upgrade pip
pip install -r backend/requirements.txt

# Install Playwright browser (Chromium only – ~150 MB)
echo ""
echo "[3/4] Installing Playwright Chromium..."
playwright install chromium

# Copy .env if it doesn't exist
echo ""
echo "[4/4] Creating .env from .env.example..."
if [ ! -f .env ]; then
  cp .env.example .env
  echo "  Created .env – edit it to add your optional Google Maps API key."
else
  echo "  .env already exists – skipping."
fi

echo ""
echo "======================================="
echo "  Setup complete!"
echo "======================================="
echo ""
echo "  To start the server:"
echo ""
echo "    source venv/bin/activate"
echo "    cd backend"
echo "    uvicorn main:app --reload --host 0.0.0.0 --port 8000"
echo ""
echo "  Then open:  http://localhost:8000"
echo ""
echo "  Click 'Refresh Listings' in the UI to start scraping."
echo "======================================="
