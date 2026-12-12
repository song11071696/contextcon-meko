#!/bin/bash
# usage: MEKO_API_KEY=... scripts/mcp_raw.sh '<json-rpc body>'
curl -sS -X POST https://mcp.mekodata.ai/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' ${MCP_SESSION:+-H "Mcp-Session-Id: $MCP_SESSION"} ${MEKO_API_KEY:+-H "Authorization: Bearer $MEKO_API_KEY"} -D /tmp/mcp_headers.txt -d "$1"
