#!/bin/bash
#
# Launcher script for the tmux-enabled AI Agent Pipeline
# Creates a 2x2 tmux grid with each agent in its own pane
# Auto-creates venv and installs dependencies if needed

set -e

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[0;33m'
NC='\033[0m' # No Color

echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${GREEN}🚀 AI Agent Pipeline - Tmux Launcher${NC}"
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

# Get script directory (where the pipeline lives)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Stay in current directory (project root) for AGENT_RULES.md lookup
PROJECT_DIR="$(pwd)"

echo "📁 Project directory: $PROJECT_DIR"
echo "📁 Pipeline directory: $SCRIPT_DIR"

# Check tmux is installed
if ! command -v tmux &> /dev/null; then
    echo -e "${YELLOW}❌ Error: tmux is not installed${NC}"
    echo "   Install with: brew install tmux (macOS)"
    exit 1
fi

# Check for .env file (API key)
if [ ! -f "$SCRIPT_DIR/.env" ] && [ ! -f "$PROJECT_DIR/.env" ]; then
    echo -e "${YELLOW}⚠️  No .env file found${NC}"
    echo "   Create one with: echo 'DEEPSEEK_API_KEY=your_key' > .env"
fi

# Setup virtual environment if needed
VENV_DIR="$SCRIPT_DIR/venv"

if [ ! -d "$VENV_DIR" ]; then
    echo -e "${YELLOW}📦 Creating virtual environment...${NC}"
    python3 -m venv "$VENV_DIR"
    
    echo "📦 Installing dependencies..."
    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip -q
    pip install -r "$SCRIPT_DIR/requirements.txt" -q
    echo -e "${GREEN}✅ Dependencies installed${NC}"
else
    source "$VENV_DIR/bin/activate"
fi

# Check if dependencies are installed
if ! python3 -c "import httpx, langgraph" 2>/dev/null; then
    echo -e "${YELLOW}📦 Installing missing dependencies...${NC}"
    pip install -r "$SCRIPT_DIR/requirements.txt" -q
    echo -e "${GREEN}✅ Dependencies updated${NC}"
fi

echo "🔧 Running pipeline..."
echo ""

# Run the pipeline from PROJECT directory (so AGENT_RULES.md is found)
# Pass the script path explicitly
python3 "$SCRIPT_DIR/agent_pipeline_tmux.py"

# Attach to the tmux session
echo ""
echo -e "${GREEN}📺 Attaching to tmux session...${NC}"
echo "   (Press Ctrl+B then D to detach)"
echo ""

tmux attach-session -t ai-pipeline
