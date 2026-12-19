@echo off
rem Runs the pack tooling from a checkout. Needs Python 3.11 or newer.
set "PYTHONPATH=%~dp0src;%PYTHONPATH%"
py -3 -m countershaft %*
