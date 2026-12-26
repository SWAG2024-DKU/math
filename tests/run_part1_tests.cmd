@echo off
setlocal
pushd "%~dp0.." || exit /b 1
python tests\run_part1_tests.py
set "rc=%errorlevel%"
popd
exit /b %rc%
