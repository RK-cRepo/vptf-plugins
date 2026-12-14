# Builds a new release of the vptf-grading plugin.
#   1. Zips plugins\vptf-grading into dist\vptf-grading-<version>.zip
#   2. Points .claude-plugin\marketplace.json at that zip on the GitHub release
#      page (tag v<version>), with its sha256 fingerprint.
# Run from this folder:  powershell -ExecutionPolicy Bypass -File .\build-release.ps1
# Then commit + push, and create GitHub release v<version> with the zip attached.

$ErrorActionPreference = 'Stop'
$Repo      = 'RK-cRepo/vptf-plugins'
$Root      = $PSScriptRoot
$PluginDir = Join-Path $Root 'plugins\vptf-grading'
$Dist      = Join-Path $Root 'dist'

$plugin  = Get-Content (Join-Path $PluginDir '.claude-plugin\plugin.json') -Raw | ConvertFrom-Json
$version = $plugin.version
$ZipName = "vptf-grading-$version.zip"
$ZipPath = Join-Path $Dist $ZipName

New-Item -ItemType Directory -Force $Dist | Out-Null
if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }

# Zip with forward-slash paths (Compress-Archive on Windows PowerShell writes
# backslashes, which breaks extraction on other machines). Skip Python cache.
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open($ZipPath, 'Create')
try {
    Get-ChildItem $PluginDir -Recurse -File -Force |
        Where-Object { $_.FullName -notmatch '\\__pycache__\\' -and $_.Extension -ne '.pyc' } |
        ForEach-Object {
            $rel = $_.FullName.Substring($PluginDir.Length + 1).Replace('\', '/')
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $rel) | Out-Null
        }
} finally { $zip.Dispose() }

$sha = (Get-FileHash $ZipPath -Algorithm SHA256).Hash.ToLower()
$url = "https://github.com/$Repo/releases/download/v$version/$ZipName"

# The plugin comes from the release zip, not a folder path, so colleagues can add
# the marketplace from a plain link with no git installed.
$json = @"
{
  "`$schema": "https://json.schemastore.org/claude-code-plugin-marketplace.json",
  "name": "vptf-tools",
  "description": "Internal Veeva instructor tools for the Vault Platform Technical Foundations (VPTF) course.",
  "owner": {
    "name": "Ranjith Ramachandran"
  },
  "plugins": [
    {
      "name": "vptf-grading",
      "version": "$version",
      "description": "Grade the VPTF capstone project against each student's training vault and produce a colour-coded Excel + CSV report.",
      "source": {
        "source": "archive",
        "url": "$url",
        "sha256": "$sha"
      }
    }
  ]
}
"@
[System.IO.File]::WriteAllText((Join-Path $Root '.claude-plugin\marketplace.json'), $json, (New-Object System.Text.UTF8Encoding $false))

Write-Host "Built version $version"
Write-Host "  Zip:         $ZipPath"
Write-Host "  Marketplace: .claude-plugin\marketplace.json -> $url"
Write-Host "Next: commit + push, then create GitHub release v$version and attach the zip."
