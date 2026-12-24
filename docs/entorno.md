# Entorno de trabajo (ambos repos)

Lo mínimo para que un agente nuevo pueda trabajar sin adivinar. Las reglas de uso están en
`AGENTS.md` de cada repo y en `REGLAS.md`; acá va solo el entorno.

## Repositorios y herramientas

- Windows, repos hermanos en `D:\Users\SP4MM3R\Documents\Proyectos IA\`: `Lista M3U` y `VibeM3U`.
  Git Bash y PowerShell son válidos; `gh` debe estar autenticado (`gh auth status`).
- **Python 3** (Lista: solo biblioteca estándar, el CI no instala nada más), **Node** (tests del
  editor), **Java 17** (VibeM3U: el CI usa Temurin 17; el editor local también lo pide) y
  **ffmpeg/ffprobe** en el PATH (mediciones y pruebas de señal).
- El disco D: ha llegado a 0 bytes libres y rompió escrituras. Si falta espacio: avisar al
  usuario, no borrar nada suyo, y apoyarse en `C:\Users\SP4MM3R\AppData\Local\Temp\opencode`
  (worktrees y builds fuera de D: funcionan bien). Manda `origin/main`, nunca una copia vieja
  en otro disco.

## VibeM3U (Android)

- SDK y emulador en `%LOCALAPPDATA%\Android\Sdk`. El AVD de trabajo es `VibeTV` (Android TV
  1920×1080, densidad 320): si no existe, créalo con ese nombre desde Android Studio o
  `avdmanager`; el nombre manda porque los comandos de `AGENTS.md` lo usan tal cual.
- Arranque sin ventana, siempre: `emulator -avd VibeTV -no-window -no-snapshot-save -no-audio`.
  Abrir un canal: `adb shell am start -n cl.streambox.tv/.MainActivity --es cl.streambox.tv.extra.OPEN_CHANNEL_IDENTITY tvg:<id>`.
  Cerrar el emulador al terminar. Si el emulador se cae solo al decodificar video, no insistas
  con la misma vía: reporta el crash y usa un fotograma real capturado de la señal.
- APK release local: `assembleRelease` + `apksigner` con la clave de depuración, desinstalando
  antes la versión oficial (firmas distintas).
- **Nunca ADB contra la TV del usuario** (Hisense) sin su permiso explícito.

## Editor web / catálogo (Lista M3U)

- El editor es `site/` (HTML/CSS/JS) servido por el auxiliar `VibeM3U/local-catalog`, que
  compila las clases Java de resolución desde `app/src/main/java` (sin copia alternativa).
- Arranque en Windows: desde Lista M3U, `.\tools\Start-CatalogEditor.ps1` (con
  `-VibeM3UPath "…"` si VibeM3U no está en la carpeta hermana). Detalle completo y flujo de
  publicación: `LOCAL_CATALOG_EDITOR.md`. El inicio no modifica ni publica nada solo.
- Validación sin tocar el repo: `python scripts/build_site_data.py --output <carpeta temp>`.

## Datos que no viven en el repo

- La guía y el catálogo publicados viven en el release fijo `datos` (ver «Trampa» en
  `docs/recetas.md`). Las copias locales de `epg.xml` etc. están stale: no editarlas.
- Credenciales: solo donde ya viven (Keystore en la TV, `gh` en el SO, secretos de Actions).
  Nunca a otro archivo, log o commit. La excepción única es el código gratuito de Highfly en
  `HIGHFLY_MANIFEST_URL` (`REGLAS.md` §1).

## Carpeta del usuario que no se toca

`experiments/direct_links_lab/` en Lista M3U no se commitea, no se borra y no entra en ningún
`git stash -u`.
