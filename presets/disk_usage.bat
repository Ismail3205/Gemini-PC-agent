@echo off
REM description: Показать использование места на всех дисках
wmic logicaldisk get caption,size,freespace
