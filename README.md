# dj-voz

Bot de música para Discord al que le hablas en el canal de voz, sin comandos:

> "DJ, ponme Besos en guerra de Morat"

## Estado

En desarrollo. Todavía no hay una versión utilizable. El siguiente paso es la fase 0: comprobar que el bot puede oír en canales de voz cifrados.

## Qué hará

- Poner canciones y controlar la reproducción por voz, en español.
- Aceptar pedidos por texto y links de YouTube o Spotify.
- Transcribir la voz en tu propio equipo con Whisper.

## Tecnología

Python, Pycord, faster-whisper, yt-dlp, ytmusicapi y FFmpeg. El detalle está en el [plan del proyecto](docs/PLAN.md).

## Privacidad

El audio se procesa en memoria y no se guarda. Si ejecutas el bot, avisa a las personas de tu servidor de que escucha mientras está en el canal.

## Aviso legal

Proyecto para uso personal y educativo, sin relación con Discord, YouTube ni Spotify. Cada persona ejecuta su propia copia y es responsable de cumplir los términos de esos servicios y las leyes de su país.

## Licencia

[MIT](LICENSE)
