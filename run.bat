@echo off
cd /d "%~dp0"
if exist .venv\.listo-2.3 goto abrir
where py >nul 2>nul && (py -3 -m venv --clear .venv) || (python -m venv --clear .venv)
.venv\Scripts\python -m pip install -r requirements.txt || goto error
echo ok> .venv\.listo-2.3
:abrir
start "" .venv\Scripts\pythonw LoxLauncher.py
exit /b
:error
echo No se pudo instalar. Comprueba que Python 3 este instalado.
pause
