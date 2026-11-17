# Pull the audit model and give Ollama a long enough context window for OpenHands.
# Run in PowerShell on the machine that will serve the model.

$ErrorActionPreference = "Stop"
$Model = "qwen2.5-coder:14b"

# OpenHands prompts are long; Ollama's default context is too small and silently truncates.
[Environment]::SetEnvironmentVariable("OLLAMA_CONTEXT_LENGTH", "32768", "User")
# Listen on all interfaces so the Docker sandbox / VM can reach it. Restrict with the firewall.
[Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:11434", "User")

Write-Host "Restart Ollama after this so the new settings apply."
ollama pull $Model
ollama show $Model
