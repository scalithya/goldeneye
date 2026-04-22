# Integrating SPARC2 with Claude Code

This guide explains how to integrate SPARC2 with Claude Code using the Model Context Protocol (MCP).

## Overview

SPARC2 provides an MCP server that allows Claude Code to:
- Analyze code files for bugs, performance issues, and improvements
- Modify code based on suggestions
- Execute code in a secure sandbox
- Search for similar code patterns
- Create git checkpoints and rollback changes
- Manage configuration

## Configuration

### Step 1: Locate Your MCP Wrapper

The SPARC2 MCP wrapper is installed at:
```
/Users/adithyarao/.nvm/versions/node/v20.17.0/lib/node_modules/@agentics.org/sparc2/sparc2-mcp-wrapper.js
```

### Step 2: Configure Claude Code Settings

Add the following to your Claude Code settings (typically in `~/.claude/settings.json` or similar):

```json
{
  "mcpServers": {
    "sparc2": {
      "command": "node",
      "args": [
        "/Users/adithyarao/.nvm/versions/node/v20.17.0/lib/node_modules/@agentics.org/sparc2/sparc2-mcp-wrapper.js"
      ],
      "workingDirectory": "/Users/adithyarao/Library/CloudStorage/GoogleDrive-adithya.rao@scaleai.ca/My Drive/Code/Acc - GoldenEye/sparc",
      "disabled": false,
      "autoApprove": [
        "analyze_code",
        "search_code"
      ],
      "env": {
        "OPENAI_API_KEY": "your_openai_api_key_here",
        "E2B_API_KEY": "your_e2b_api_key_here",
        "SPARC2_CONFIG_PATH": "/Users/adithyarao/Library/CloudStorage/GoogleDrive-adithya.rao@scaleai.ca/My Drive/Code/Acc - GoldenEye/sparc/config/sparc2-config.toml",
        "SPARC2_AGENT_CONFIG_PATH": "/Users/adithyarao/Library/CloudStorage/GoogleDrive-adithya.rao@scaleai.ca/My Drive/Code/Acc - GoldenEye/sparc/config/agent-config.toml",
        "OPENAI_MODEL": "gpt-4o"
      },
      "timeout": 300
    }
  }
}
```

### Step 3: Update Environment Variables

Make sure your `.env` file in the `sparc` directory has the required API keys:
- `OPENAI_API_KEY` - Required
- `E2B_API_KEY` - **Still needed** for code execution features

You can get an E2B API key from: https://e2b.dev/

## Available MCP Tools

Once configured, Claude Code will have access to these SPARC2 tools:

### 1. analyze_code
Analyzes code files for issues and improvements.

**Example usage in Claude Code:**
```
"Can you analyze the file backend/app/core/database.py for performance issues?"
```

**Parameters:**
- `files`: Array of file paths to analyze
- `task`: Description of what to analyze for

### 2. modify_code
Applies modifications to code files based on suggestions.

**Example usage:**
```
"Use SPARC2 to optimize the database connection handling in database.py"
```

**Parameters:**
- `files`: Array of file paths to modify
- `task`: Description of modifications to make

**Note:** This requires approval by default (not in autoApprove list)

### 3. execute_code
Executes code in a secure sandbox.

**Example usage:**
```
"Execute this Python script in a sandbox to test it"
```

**Parameters:**
- `code`: Code to execute
- `language`: Programming language (python, javascript, typescript)

**Note:** Requires E2B_API_KEY to be configured

### 4. search_code
Searches for similar code changes in the vector database.

**Example usage:**
```
"Search for similar performance optimizations we've done before"
```

**Parameters:**
- `query`: Search query
- `limit`: Maximum number of results (optional)

### 5. create_checkpoint
Creates a git checkpoint for version control.

**Example usage:**
```
"Create a checkpoint before making these database changes"
```

**Parameters:**
- `name`: Checkpoint name/message

### 6. rollback
Rolls back to a previous checkpoint.

**Example usage:**
```
"Rollback to the checkpoint we made before the database changes"
```

**Parameters:**
- `commit`: Commit hash to rollback to

### 7. config
Manages SPARC2 configuration.

**Example usage:**
```
"What's the current SPARC2 diff mode configuration?"
```

**Parameters:**
- `action`: Action to perform (get, set, list)
- `key`: Configuration key (for get/set)
- `value`: Configuration value (for set)

## Auto-Approve Settings

The configuration includes auto-approve for:
- `analyze_code` - Safe read-only operation
- `search_code` - Safe read-only operation

The following tools require manual approval:
- `modify_code` - Modifies files
- `execute_code` - Executes code
- `create_checkpoint` - Creates git commits
- `rollback` - Modifies git history
- `config` - Changes configuration

You can add more tools to the `autoApprove` list if you want Claude Code to use them without asking for permission.

## Usage Examples

### Analyzing Code
```
"Use SPARC2 to analyze my Python files in the backend/app directory for security issues"
```

### Code Modification
```
"Can you use SPARC2 to refactor the database connection handling to use connection pooling?"
```

### Testing Code
```
"Execute this function in a sandbox and show me the output"
```

### Search for Patterns
```
"Search for how we've handled API rate limiting in previous code changes"
```

### Version Control
```
"Create a checkpoint before we start refactoring the authentication system"
```

## Troubleshooting

### MCP Server Not Starting

1. Check that Deno is in your PATH:
   ```bash
   export PATH="/Users/adithyarao/.deno/bin:$PATH"
   ```

2. Verify the wrapper file exists:
   ```bash
   ls -la /Users/adithyarao/.nvm/versions/node/v20.17.0/lib/node_modules/@agentics.org/sparc2/sparc2-mcp-wrapper.js
   ```

3. Check Claude Code logs for MCP server errors

### API Key Issues

1. Verify your `.env` file has the correct API keys
2. Make sure the `env` section in the MCP configuration matches your `.env` file
3. Test your OpenAI API key: `curl -H "Authorization: Bearer $OPENAI_API_KEY" https://api.openai.com/v1/models`

### Code Execution Not Working

This requires E2B API key. Get one from https://e2b.dev/ and add it to your `.env` file:
```
E2B_API_KEY=your_actual_e2b_key_here
```

## Performance Notes

- **analyze_code**: Fast for small files, slower for large codebases
- **modify_code**: Can take 30-60 seconds depending on complexity
- **execute_code**: Fast, usually completes in 2-5 seconds
- **search_code**: Fast vector search, usually under 1 second

## Security Considerations

1. The MCP server has full access to your codebase in the working directory
2. Code execution happens in an isolated E2B sandbox (secure)
3. Modifications require approval unless added to `autoApprove`
4. API keys are passed through environment variables (keep them secure)
5. Git operations are real - checkpoints create actual commits

## Next Steps

1. Get an E2B API key and add it to `.env`
2. Restart Claude Code after adding the MCP configuration
3. Try analyzing a file: "Use SPARC2 to analyze [filename]"
4. Monitor the first few operations to ensure everything works correctly
