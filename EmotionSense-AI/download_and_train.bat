@echo off
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo Run start.bat once first to create the local Python environment.
 pause
 exit /b 1
)
echo This step downloads public datasets and a multilingual pretrained checkpoint.
echo Expected data download: a few MB to tens of MB, depending on dataset revisions.
echo Expected XLM-RoBERTa-base checkpoint: approximately 1.1 GB.
echo AI Python dependencies including PyTorch may require several hundred MB.
choice /M "Continue with AI dependencies and dataset downloads"
if errorlevel 2 exit /b 0
%PY% -m pip install -r requirements-ai.txt
if errorlevel 1 (
 echo Retrying package installation with trusted PyPI hosts due to SSL certificate issues...
 %PY% -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements-ai.txt
)
if errorlevel 1 goto failed
%PY% -m ai_engine.preprocessing.download_public_datasets --output datasets/public_emotions.csv
if errorlevel 1 goto failed
echo Dataset is ready. Starting fine-tuning on CPU/GPU detected by PyTorch.
%PY% -m ai_engine.training.train --data datasets/public_emotions.csv --epochs 2 --batch-size 2 --output ai_engine/models/active
if errorlevel 1 goto failed
echo Training complete. Inspect ai_engine\models\active\metrics.json before demo.
pause
exit /b 0
:failed
echo The AI setup did not complete. Review the error above; no metrics are claimed.
pause
exit /b 1
