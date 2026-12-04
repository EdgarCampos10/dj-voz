# dj-voz

Bot de música para Discord al que le hablas en el canal de voz, sin comandos:

> "DJ, ponme Besos en guerra de Morat"

## Estado

En desarrollo. Hay un prototipo para Windows que oye, entiende órdenes en español y pone música. Falta para la versión 1.0: [estado del plan](docs/PLAN.md#estado-3-de-diciembre-de-2026).

## Qué hará

- Poner canciones y controlar la reproducción por voz, en español.
- Aceptar pedidos por texto y links de YouTube o Spotify.
- Transcribir la voz en tu propio equipo con Whisper.

## Probar el prototipo

Necesitas [uv](https://docs.astral.sh/uv/), FFmpeg, [Deno](https://deno.com) (lo usa yt-dlp) y un token de bot en `.env`. Cómo crear el bot: [fase 0](docs/FASE0.md).

### Aplicación de Windows

Genera el instalador (necesita [Inno Setup](https://jrsoftware.org/isinfo.php): `winget install JRSoftware.InnoSetup`):

```powershell
.\scripts\construir.ps1
```

El resultado es `dist\instalador\DJ-voz-Setup.exe` (unos 700 MB con las librerías de NVIDIA; con `-SinGpu` bastante menos). Instala «DJ voz» para tu usuario, con acceso en el menú Inicio, y se desinstala desde Aplicaciones de Windows.

En la ventana pegas el token una vez, enciendes o apagas el bot y cambias los ajustes. **Cerrar la ventana apaga el bot.** Los datos quedan en `%LOCALAPPDATA%\dj-voz`. El equipo necesita tener FFmpeg y Deno instalados.

Para abrir la ventana sin instalar: `uv run dj-voz-app`.

### Terminal

Encender (queda en segundo plano):

```powershell
.\scripts\iniciar.ps1
```

Apagar:

```powershell
.\scripts\detener.ps1
```

Con una GPU NVIDIA la transcripción es mucho más rápida. Instala una vez las librerías (descarga unos 600 MB):

```powershell
uv sync --extra gpu
```

Sin ellas el bot usa la CPU. Con GPU, además, baja la música en cuanto oye «DJ».

El registro queda en `logs/dj.log`. Para verlo en directo en la terminal, usa `uv run dj-voz`.

Entra a un canal de voz, escribe `@DJ entra` y di "DJ, ponme Besos en guerra de Morat".

| Orden | Voz (empieza con "DJ") o texto (menciona al bot) |
|---|---|
| Poner o encolar | `pon <canción>` o `pon <link de YouTube>` (los links, por texto) |
| Que sea la siguiente | `la siguiente que sea <canción>`, `después pon <canción>` |
| Control | `salta`, `pausa`, `sigue`, `sube el volumen`, `baja el volumen` |
| Otra versión | `la otra`, `otra versión`, `esa no era` |
| Parar del todo | `para la música` |
| Automático | `activa automático`, `quita el automático` |
| Cola | `cola`, `limpia la cola` |
| Canal | `entra`, `vete` |

Si el canal queda sin personas, el bot se sale a los 5 minutos (ajustable). Cuando se acaba lo que pediste, el bot sigue con canciones parecidas (radio de YouTube Music) hasta que digas «DJ, para la música» o «DJ, vete». Un pedido nuevo interrumpe la canción automática.

## Tecnología

Python, Pycord, faster-whisper, yt-dlp, ytmusicapi y FFmpeg. El detalle está en el [plan del proyecto](docs/PLAN.md).

## Privacidad

El audio se procesa en memoria y no se guarda. Si ejecutas el bot, avisa a las personas de tu servidor de que escucha mientras está en el canal.

## Aviso legal

Proyecto para uso personal y educativo, sin relación con Discord, YouTube ni Spotify. Cada persona ejecuta su propia copia y es responsable de cumplir los términos de esos servicios y las leyes de su país.

## Licencia

[MIT](LICENSE)
