# SPARC2 Setup

This directory contains the SPARC2 installation and configuration for the GoldenEye project.

## What is SPARC2?

SPARC2 is an intelligent coding agent framework built to automate and streamline software development. It combines secure execution environments, version control, and Model Context Protocol (MCP) capabilities.

Key features:
- Automated code analysis and modification
- Secure code execution in sandboxed environments
- Git integration with checkpointing and rollbacks
- Vector search for code patterns
- MCP server for AI agent integration

## Installation

SPARC2 has been installed globally via npm:

```bash
npm install -g @agentics.org/sparc2
```

### Prerequisites

SPARC2 requires Deno runtime. It has been installed at:
```
/Users/adithyarao/.deno/bin/deno
```

To ensure Deno is in your PATH, add this to your shell profile (.zshrc, .bashrc, etc.):
```bash
export PATH="/Users/adithyarao/.deno/bin:$PATH"
```

## Configuration

### Environment Variables

1. Copy `.env.example` to `.env` (if not already created)
2. Fill in your API keys:
   - `OPENAI_API_KEY`: Required for AI-powered analysis
   - `E2B_API_KEY`: Required for code execution
   - `OPENROUTER_API_KEY`: Optional, for alternative AI models
   - `MCP_SECRET_KEY`: Optional, for MCP server authentication

### Configuration Files

Configuration files are located in the `config/` directory:

- `config/sparc2-config.toml`: General SPARC2 configuration
- `config/agent-config.toml`: Agent-specific configuration

## Usage

### Basic Commands

Analyze code files:
```bash
sparc2 analyze --files path/to/file.js
```

Modify code based on suggestions:
```bash
sparc2 modify --files path/to/file.js --suggestions "Fix performance issues"
```

Execute code in a sandbox:
```bash
sparc2 execute --file path/to/file.js --language javascript
```

Search for similar code changes:
```bash
sparc2 search --query "Fix bug in authentication"
```

Create a checkpoint:
```bash
sparc2 checkpoint --message "Implemented new feature"
```

Rollback to a checkpoint:
```bash
sparc2 rollback --commit abc123
```

### MCP Server

Start the MCP HTTP API server:
```bash
sparc2 api --port 3001
```

Start the MCP stdio server:
```bash
sparc2 mcp
```

## Claude Code Integration

SPARC2 can be integrated directly with Claude Code through MCP! This allows you to use SPARC2's powerful code analysis, modification, and execution tools directly from Claude Code.

**Quick Setup:**

1. Add the MCP server configuration to your Claude Code settings
2. Copy the configuration from `claude-code-mcp-config.json`
3. Get an E2B API key from https://e2b.dev/ and add it to `.env`
4. Restart Claude Code

**Example commands you can use in Claude Code:**
- "Use SPARC2 to analyze this file for performance issues"
- "Can SPARC2 help refactor this function?"
- "Execute this code in a sandbox using SPARC2"
- "Search for similar code patterns we've used before"

**For detailed setup instructions, see:** `CLAUDE_CODE_INTEGRATION.md`

## Documentation

For more information, visit:
- GitHub: https://github.com/agenticsorg/sparc2
- SPARC2 Documentation: See the official README in the repository

## Project Structure

```
sparc/
├── config/
│   ├── sparc2-config.toml           # Main SPARC2 configuration
│   └── agent-config.toml             # Agent-specific configuration
├── .env                              # Environment variables (not in git)
├── .env.example                      # Example environment variables
├── .gitignore                        # Git ignore file
├── README.md                         # This file
├── CLAUDE_CODE_INTEGRATION.md        # Detailed Claude Code setup guide
└── claude-code-mcp-config.json       # Ready-to-use MCP configuration
```

## Next Steps

1. Update the `.env` file with your actual API keys
2. Test the installation with a simple analysis command
3. Explore the different processing modes and execution modes
4. Integrate with your existing development workflow
