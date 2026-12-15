@echo off
rem Runs setup_dependencies.py with the Python installed on this computer.
where py >nul 2>nul && (py -3 "%~dp0setup_dependencies.py" %* & goto end)
where python >nul 2>nul && (python "%~dp0setup_dependencies.py" %* & goto end)
echo Python 3.8 or newer is required: https://www.python.org/downloads/
echo Or install the Visual C++ Redistributable yourself:
echo   https://aka.ms/vs/17/release/vc_redist.x86.exe
echo   https://aka.ms/vs/17/release/vc_redist.x64.exe
:end
pause
