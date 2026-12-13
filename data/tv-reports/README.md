# Informes de señales de la TV

VibeM3U 0.7.04+ sube aquí, una vez al día y solo si la TV está vinculada a GitHub, cuántas veces
abrió y falló cada versión (URL pública sin token) en la TV. El workflow «Informes de señales de la
TV» los suma a `backups.json` (`tv` / `principal_tv`) y los borra (`scripts/apply_tv_reports.py`).
