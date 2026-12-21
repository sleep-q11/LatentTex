@echo off
setlocal
if not defined GODOT4 set "GODOT4=D:\softwave\develop\godot\Godot_v4.6.2-stable_win64.exe\Godot_v4.6.2-stable_win64.exe"
if not exist "%GODOT4%" (
    echo Set GODOT4 to the Godot 4.6 executable.
    pause
    exit /b 1
)
"%GODOT4%" --path "%~dp0." --rendering-method forward_plus --rendering-driver vulkan res://street/street.tscn
