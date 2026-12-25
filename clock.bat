@echo off
rem Registra a cada 10 s o desempenho dos processadores logicos 0 e 2.
rem Valor em % da frequencia base: acima de 100 = turbo. Ctrl+C para parar.
echo hora;processador;desempenho_pct
powershell -NoProfile -Command "while($true){ $t = Get-Date -Format HH:mm:ss; Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation | Where-Object { $_.Name -eq '0,0' -or $_.Name -eq '0,2' } | ForEach-Object { '{0};{1};{2}' -f $t, $_.Name, $_.PercentProcessorPerformance } | Tee-Object -FilePath clock.csv -Append; Start-Sleep -Seconds 10 }"