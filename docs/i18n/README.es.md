<h1 align="center">Live Subtitles</h1>

<p align="center">
  <img src="https://img.shields.io/badge/release-v0.2.0-f59e0b?style=flat-square" alt="Release" />
  <a href="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml"><img src="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb?style=flat-square" alt="License" /></a>
  <a href="https://github.com/xiaojuju11/live-subtitles/stargazers"><img src="https://img.shields.io/github/stars/xiaojuju11/live-subtitles?style=flat-square&color=0ea5e9" alt="Stars" /></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4?style=flat-square" alt="Windows" />
</p>

<p align="center">
  <a href="../../README.md">简体中文</a> |
  <a href="README.en.md">English</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.ko.md">한국어</a> |
  <strong>Español</strong>
</p>

<p align="center">
  Mira clases en línea, reuniones o videos en completo silencio y sin auriculares: subtítulos flotantes en tiempo real en CPU, capturas limpias de diapositivas y notas automáticas en doble archivo Markdown.
</p>

<p align="center">
  <img src="../assets/hero-cards-en.svg" width="96%" alt="Live Subtitles Overview" />
</p>

---

## Características Principales

- **Captura Silenciosa por Aplicación (Sin Controladores Virtuales):** Usa `Process Loopback` nativo de Windows para silenciar únicamente la aplicación de video seleccionada mientras captura su flujo de audio limpio.
- **Reconocimiento de Voz 100% Local y Gratuito en CPU:** Impulsado por `sherpa-onnx` (`Paraformer int8` + `Silero VAD` + puntuación automática), ideal para portátiles ligeros sin GPU dedicada.
- **Modo Puro con Clic Transparente (`Alt+L`):** Oculta la barra de controles y permite que los clics del ratón pasen directamente a la ventana inferior.
- **Captura Limpia de Diapositivas (`Alt+P`):** Oculta instantáneamente los subtítulos durante la captura para insertar imágenes limpias con marca de tiempo en `*_raw.md`.
- **Doble Archivo Markdown:** Transcripción original a prueba de fallos (`*_raw.md`) + resumen estructurado con IA (`*_summary.md`) mediante cualquier API compatible con OpenAI.

---

## Inicio Rápido

```powershell
git clone https://github.com/xiaojuju11/live-subtitles.git
cd live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m live_subtitles
```

## Licencia

Distribuido bajo la licencia [MIT License](../../LICENSE).
