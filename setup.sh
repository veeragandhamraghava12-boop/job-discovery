#!/bin/bash
set -e
cd "$(dirname "$0")"

echo ""
echo "======================================"
echo "  Job Discovery — Setup"
echo "======================================"
echo ""

# ── 1. Check Python ───────────────────────────────────────────────────────────
echo "[1/5] Checking Python 3..."
if ! command -v python3 &>/dev/null; then
  echo "ERROR: Python 3 is not installed."
  echo "  Mac:     brew install python"
  echo "  Linux:   sudo apt install python3 python3-venv"
  exit 1
fi
python3 --version

# ── 2. Check Node / npm ───────────────────────────────────────────────────────
echo ""
echo "[2/5] Checking Node.js & npm..."
if ! command -v node &>/dev/null || ! command -v npm &>/dev/null; then
  echo "ERROR: Node.js / npm is not installed."
  echo "  Mac:     brew install node"
  echo "  Linux:   sudo apt install nodejs npm"
  exit 1
fi
node --version
npm --version

# ── 3. Python virtual environment + dependencies ──────────────────────────────
echo ""
echo "[3/5] Setting up Python virtual environment..."
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip --quiet
pip install -r requirements.txt

echo ""
echo "  Installing Playwright browsers..."
playwright install

# ── 4. React UI dependencies ──────────────────────────────────────────────────
echo ""
echo "[4/5] Installing React UI dependencies..."
cd ui
npm install
cd ..

# ── 5. Done ───────────────────────────────────────────────────────────────────
echo ""
echo "[5/5] Setup complete!"
echo ""
echo "======================================"
echo "  To start the app, run:"
echo "    ./start.sh"
echo ""
echo "  Then open: http://localhost:3000"
echo "======================================"
echo ""
