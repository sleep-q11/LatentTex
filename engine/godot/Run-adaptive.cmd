@echo off
setlocal
if not defined GODOT4 set "GODOT4=D:\softwave\develop\godot\Godot_v4.6.2-stable_win64.exe\Godot_v4.6.2-stable_win64.exe"
if not exist "%GODOT4%" (
    echo Open adaptive.tscn in Godot 4.6 or set GODOT4 to the Godot executable.
    pause
    exit /b 1
)
"%GODOT4%" --path "%~dp0." --rendering-method mobile --rendering-driver vulkan res://adaptive.tscn
