# Unattended Flux LoRA training wrapper for ai-toolkit.
# Writes DONE.txt on success (and optionally copies the adapter into a
# ComfyUI loras folder) or FAILED.txt with the tail of the log.
#
#   $env:TOOLKIT_DIR   = "C:\path\to\ai-toolkit"
#   $env:JOB_DIR       = "C:\path\to\lora-job"      # contains example.yaml
#   $env:JOB_CONFIG    = "example.yaml"                # optional, default example.yaml
#   $env:LORA_NAME     = "flux_lora_16gb"              # output folder / file name
#   $env:COMFY_LORAS   = "C:\path\to\ComfyUI\models\loras"  # optional

$ErrorActionPreference = "Continue"
if (-not $env:TOOLKIT_DIR) { throw "Set TOOLKIT_DIR to your ai-toolkit checkout" }
if (-not $env:JOB_DIR)     { throw "Set JOB_DIR to the job folder (config, output, signals)" }

$Toolkit = $env:TOOLKIT_DIR
$JobDir  = $env:JOB_DIR
$Config  = if ($env:JOB_CONFIG) { $env:JOB_CONFIG } else { "example.yaml" }
$Name    = if ($env:LORA_NAME)  { $env:LORA_NAME }  else { "flux_lora_16gb" }
$Python  = Join-Path $Toolkit "venv\Scripts\python.exe"

Remove-Item (Join-Path $JobDir "DONE.txt"), (Join-Path $JobDir "FAILED.txt") -ErrorAction SilentlyContinue
$env:PYTHONUTF8 = "1"
$env:HF_HUB_OFFLINE = "1"
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:DISABLE_TELEMETRY = "YES"
$env:PYTORCH_CUDA_ALLOC_CONF = "expandable_segments:True"

Set-Location $Toolkit
Get-Date -Format s | Out-File (Join-Path $JobDir "train_started.txt")
& $Python run.py (Join-Path $JobDir $Config) *>> (Join-Path $JobDir "train.log")
$Code = $LASTEXITCODE

$Adapter = Get-ChildItem (Join-Path $JobDir "output\$Name") -Filter "$Name.safetensors" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($Code -eq 0 -and $Adapter) {
  $Copied = ""
  if ($env:COMFY_LORAS) {
    $Dest = Join-Path $env:COMFY_LORAS "$Name.safetensors"
    Copy-Item $Adapter.FullName $Dest -Force
    $Copied = "; copied to $Dest"
  }
  "finished $(Get-Date -Format s); adapter=$($Adapter.FullName)$Copied" | Out-File (Join-Path $JobDir "DONE.txt")
} else {
  "exit=$Code $(Get-Date -Format s)`n" | Out-File (Join-Path $JobDir "FAILED.txt")
  Get-Content (Join-Path $JobDir "train.log") -Tail 40 | Out-File (Join-Path $JobDir "FAILED.txt") -Append
}
