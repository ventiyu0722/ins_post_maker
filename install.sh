#!/bin/bash
set -e

REPO_URL="https://github.com/yufei-eng/ins_post_maker.git"
INSTALL_DIR="$HOME/.local/share/ins_post_maker"
SKILL_NAME="ins-post"

echo "Installing INS Post Maker..."

if [ -d "$INSTALL_DIR" ]; then
    echo "Updating existing installation..."
    cd "$INSTALL_DIR" && git pull
else
    git clone "$REPO_URL" "$INSTALL_DIR"
fi

cd "$INSTALL_DIR/skills/$SKILL_NAME"
pip install -r requirements.txt 2>/dev/null || pip3 install -r requirements.txt

# Symlink for Claude Code
CLAUDE_SKILL_DIR="$HOME/.claude/skills/$SKILL_NAME"
mkdir -p "$(dirname "$CLAUDE_SKILL_DIR")"
ln -sfn "$INSTALL_DIR/skills/$SKILL_NAME" "$CLAUDE_SKILL_DIR"

# Symlink for Cursor
CURSOR_SKILL_DIR="$HOME/.cursor/skills/$SKILL_NAME"
mkdir -p "$(dirname "$CURSOR_SKILL_DIR")"
ln -sfn "$INSTALL_DIR/skills/$SKILL_NAME" "$CURSOR_SKILL_DIR"

if [ ! -f "$INSTALL_DIR/skills/$SKILL_NAME/config.json" ]; then
    cp "$INSTALL_DIR/skills/$SKILL_NAME/config.json.example" "$INSTALL_DIR/skills/$SKILL_NAME/config.json"
    echo ""
    echo "IMPORTANT: Edit config.json with your Compass API token:"
    echo "  $INSTALL_DIR/skills/$SKILL_NAME/config.json"
fi

echo ""
echo "INS Post Maker installed successfully!"
echo "  Skill dir: $INSTALL_DIR/skills/$SKILL_NAME"
