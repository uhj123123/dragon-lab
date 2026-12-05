# Example environment setup used on a Windows GPU node.
# Adjust TOOLKIT_DIR and the PyTorch CUDA wheel for your machine.
#
#   $env:TOOLKIT_DIR = "C:\path\to\ai-toolkit"

$ErrorActionPreference = "Continue"
if (-not $env:TOOLKIT_DIR) { throw "Set TOOLKIT_DIR to your ai-toolkit checkout" }

# Optional: prepend local git / uv if they are not already on PATH.
# $env:Path = "C:\path\to\git\cmd;C:\path\to\uv;" + $env:Path

Set-Location $env:TOOLKIT_DIR
uv venv venv --python 3.12
$Python = Join-Path $env:TOOLKIT_DIR "venv\Scripts\python.exe"
uv pip install --python $Python torch==2.13.0 torchvision==0.28.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu130
uv pip install --python $Python -r requirements.txt
& $Python -c "import torch; print('TORCH', torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
"SETUP_FINISHED"
