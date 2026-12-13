# Informes de señales de la TV

VibeM3U 0.7.04+ sube aquí, una vez al día y solo si la TV está vinculada a GitHub, cuántas veces
abrió y falló cada versión en la TV, **cifrado** con `data/tv-reports-public.pem` (nombre al azar,
sin fecha). El workflow «Informes de señales de la TV» los descifra con el secreto
`TV_REPORTS_PRIVATE_KEY`, los suma al resumen cifrado `data/tv-stats.enc.json` y los borra
(`scripts/apply_tv_reports.py`).
