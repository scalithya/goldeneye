# MCP Server Setup - SPARC2

This document explains the MCP (Model Context Protocol) server configuration for SPARC2 integration with Claude Code.

## Configuration Files

- **`.mcp.json`** - Active MCP server configuration (contains API keys, NOT in git)
- **`.mcp.json.example`** - Template for MCP configuration
- **`~/.claude/settings.json`** - Claude Code settings with enabled servers

## What Was Configured

### 1. Project-Level MCP Configuration

Created `.mcp.json` in the project root with SPARC2 MCP server configuration:
- Server command points to the globally installed SPARC2 MCP wrapper
- Environment variables include your OpenAI API key
- Configuration paths point to the SPARC2 config files in `sparc/config/`

### 2. Claude Code Settings

Updated `~/.claude/settings.json` to enable the SPARC2 server:
```json
{
  "enabledMcpjsonServers": ["sparc2"]
}
```

### 3. Git Protection

Created `.gitignore` to prevent accidentally committing `.mcp.json` with API keys.

## How to Use

### Restart Claude Code

After the configuration is added, restart Claude Code to load the SPARC2 MCP server.

### Available SPARC2 Tools

Once enabled, you can use these commands in Claude Code:

**Code Analysis:**
```
"Analyze this file using SPARC2 for performance issues"
"Use SPARC2 to find bugs in backend/app/core/database.py"
```

**Code Modification:**
```
"Can SPARC2 refactor this function to use async/await?"
"Use SPARC2 to optimize the database connection handling"
```

**Code Execution:**
```
"Execute this Python code in SPARC2's sandbox"
"Run this function and show me the output"
```
*Note: Requires E2B API key*

**Code Search:**
```
"Search SPARC2's vector store for similar authentication patterns"
"Find similar performance optimizations we've done before"
```

**Version Control:**
```
"Create a SPARC2 checkpoint before we start refactoring"
"Rollback to the last checkpoint"
```

## Next Steps

1. **Get E2B API Key** (optional, for code execution):
   - Visit: https://e2b.dev/
   - Sign up and get your API key
   - Update `.mcp.json` with your E2B key

2. **Restart Claude Code**:
   - Close and reopen Claude Code
   - The SPARC2 MCP server should start automatically

3. **Test the Integration**:
   ```
   "List available MCP tools"
   ```
   You should see SPARC2 tools listed.

4. **Try a Simple Command**:
   ```
   "Use SPARC2 to analyze sparc/README.md"
   ```

## Troubleshooting

### Server Not Starting

Check the Claude Code logs for errors. Common issues:
- Node.js not in PATH
- SPARC2 wrapper file not found
- API key issues

### Deno Not Found

Make sure Deno is in your PATH:
```bash
export PATH="/Users/adithyarao/.deno/bin:$PATH"
```

Add this to your shell profile (`~/.zshrc` or `~/.bashrc`).

### Permission Issues

If Claude Code asks for permission to use SPARC2 tools, approve them. You can add tools to an auto-approve list if needed.

## Security Notes

- `.mcp.json` contains API keys and is excluded from git
- Never commit `.mcp.json` to version control
- Use `.mcp.json.example` as a template for team members
- The MCP wrapper starts a server process that Claude Code communicates with

## Configuration Paths

- MCP wrapper: `/Users/adithyarao/.nvm/versions/node/v20.17.0/lib/node_modules/@agentics.org/sparc2/sparc2-mcp-wrapper.js`
- SPARC2 config: `/Users/adithyarao/Library/CloudStorage/GoogleDrive-adithya.rao@scaleai.ca/My Drive/Code/Acc - GoldenEye/sparc/config/sparc2-config.toml`
- Agent config: `/Users/adithyarao/Library/CloudStorage/GoogleDrive-adithya.rao@scaleai.ca/My Drive/Code/Acc - GoldenEye/sparc/config/agent-config.toml`

## Learn More

- Full SPARC2 documentation: `sparc/README.md`
- Detailed integration guide: `sparc/CLAUDE_CODE_INTEGRATION.md`
- SPARC2 GitHub: https://github.com/agenticsorg/sparc2
