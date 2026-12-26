# Deploy or update the Docker Hugging Face Space for Advanced RAG (root Dockerfile).
#
# Requires:
#   $env:HF_TOKEN        - Hugging Face write token
#   $env:GOOGLE_API_KEY  - local check only; set the same name as a Space secret after deploy
#
# Optional:
#   $env:SPACE_NAME  (default: RAG-Spaces-Deploy)
#   $env:HF_USER      (auto-detected if omitted)
#
# Usage:
#   $env:HF_TOKEN = ""
#   $env:GOOGLE_API_KEY = ""
#   .\scripts\deploy_hf_space.ps1

$ErrorActionPreference = "Stop"

$SpaceName = if ($env:SPACE_NAME) { $env:SPACE_NAME } else { "RAG-Spaces-Deploy" }
$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

if (-not $env:HF_TOKEN) {
    Write-Error "HF_TOKEN is required (Hugging Face write token)."
}
if (-not $env:GOOGLE_API_KEY) {
    Write-Error "GOOGLE_API_KEY is required locally. Also add GOOGLE_API_KEY as a Space secret in Settings -> Secrets."
}

$env:HUGGING_FACE_HUB_TOKEN = $env:HF_TOKEN

$Py = $env:PYTHON
if (-not $Py) {
    if (Get-Command python -ErrorAction SilentlyContinue) { $Py = "python" }
    elseif (Get-Command py -ErrorAction SilentlyContinue) { $Py = "py" }
    else { throw "Python is required (huggingface_hub)." }
}

$HfUser = $env:HF_USER
if (-not $HfUser) {
    $HfUser = & $Py -c "from huggingface_hub import HfApi; import os; print(HfApi(token=os.environ['HF_TOKEN']).whoami()['name'])"
}

$RepoId = "$HfUser/$SpaceName"
Write-Host "[deploy] Target Space: https://huggingface.co/spaces/$RepoId"

$createPy = @"
from huggingface_hub import HfApi
import os
api = HfApi(token=os.environ['HF_TOKEN'])
repo_id = '$RepoId'
try:
    api.repo_info(repo_id=repo_id, repo_type='space')
    print(f'[deploy] Space exists: {repo_id}')
except Exception:
    print(f'[deploy] Creating Docker Space: {repo_id}')
    api.create_repo(repo_id=repo_id, repo_type='space', space_sdk='docker', private=False)
"@
& $Py -c $createPy

Write-Host "[deploy] Uploading repository files to Space..."

$exclude = @(
    ".git/*", "**/__pycache__/**", "**/.next/**", ".venv/**",
    "qdrant_storage/**", "uploaded_documents/**", "*.db", "frontend/node_modules/**"
)

if (Get-Command huggingface-cli -ErrorAction SilentlyContinue) {
    $args = @(
        "upload", $RepoId, ".", ".",
        "--repo-type", "space",
        "--commit-message", "Deploy Advanced RAG Space"
    )
    foreach ($pat in $exclude) { $args += @("--exclude", $pat) }
    Push-Location $RootDir
    try { & huggingface-cli @args } finally { Pop-Location }
}
elseif (Get-Command hf -ErrorAction SilentlyContinue) {
    $args = @(
        "upload", $RepoId, ".", ".",
        "--repo-type", "space",
        "--commit-message", "Deploy Advanced RAG Space"
    )
    foreach ($pat in $exclude) { $args += @("--exclude", $pat) }
    Push-Location $RootDir
    try { & hf @args } finally { Pop-Location }
}
else {
    $uploadPy = @"
from huggingface_hub import HfApi
import os
api = HfApi(token=os.environ['HF_TOKEN'])
api.upload_folder(
    folder_path=r'$RootDir',
    repo_id='$RepoId',
    repo_type='space',
    commit_message='Deploy Advanced RAG Space',
    ignore_patterns=$($exclude | ConvertTo-Json -Compress),
)
print('[deploy] Upload complete via huggingface_hub.')
"@
    & $Py -c $uploadPy
}

Write-Host @"

[deploy] Done.

IMPORTANT - Space secrets (Hugging Face UI):
  1. Open https://huggingface.co/spaces/$RepoId/settings
  2. Add secret: GOOGLE_API_KEY = your Google AI Studio key
  3. Restart the Space if needed

Space URL: https://huggingface.co/spaces/$RepoId

"@
