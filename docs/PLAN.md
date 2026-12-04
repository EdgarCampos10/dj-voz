# DJ por voz para Discord: plan del proyecto

Versión 1 · 2 de diciembre de 2026

## 1. Objetivo

Un bot de música para Discord al que se le habla en el canal de voz, sin comandos:

> "DJ, ponme Besos en guerra de Morat"

El bot entiende la frase, busca la canción y la reproduce. También acepta mensajes de texto normales y links de YouTube o Spotify.

### Qué debe hacer la versión 1.0

| Función | Ejemplo |
|---|---|
| Poner canción por voz | "DJ, ponme Besos en guerra de Morat" |
| Controlar por voz | "DJ salta", "DJ pausa", "DJ sigue", "DJ baja el volumen", "DJ vete" |
| Pedir por texto | `@DJ ponme algo de Shakira` |
| Links | `@DJ pon https://youtu.be/...` o un link de canción de Spotify |
| Cola | Varias canciones en fila, ver qué sigue |
| Confirmar | El bot escribe en el chat qué puso ("Pongo *Besos en guerra*, Morat y Juanes") |

### Fuera de la versión 1.0 (para después)

- Frases libres con IA ("pon algo para estudiar").
- Respuestas habladas del bot.
- Playlists y álbumes de Spotify (ver riesgos).
- Panel web, Docker, servidor 24/7.

## 2. Qué encontramos al investigar

### 2.1 No existe un proyecto que haga esto bien

Hay muchos bots de música de código abierto, pero todos usan comandos. Los pocos con voz están abandonados, son experimentos o no se centran en música (ver la tabla del anexo). Hacer uno propio tiene sentido, apoyado en librerías maduras.

### 2.2 El punto difícil: que el bot oiga

Desde el 2 de marzo de 2026 Discord cifra todas las llamadas de voz de punta a punta (protocolo DAVE). Para oír, el bot tiene que descifrar el audio de cada persona. Estado actual:

| Librería | Estado de recibir voz con DAVE |
|---|---|
| `@discordjs/voice` (Node.js) | Versión estable 0.19.2 tiene un fallo que corta el audio ([#11653](https://github.com/discordjs/discord.js/issues/11653)). Se arregló el 21 de noviembre de 2026, pero solo está en versiones de desarrollo. |
| Pycord (Python) | La versión publicada 2.8.1 no puede recibir voz (comprobado el 3 de diciembre de 2026). La recepción con DAVE está en el [PR 3159](https://github.com/Pycord-Development/pycord/pull/3159), sin fusionar; usamos su commit `673a315`. |
| discord.py 2.7.1 + `voice-recv` | Funciona solo con forks de la comunidad. Hay reportes de fallos. |

Conclusión: ninguna opción está garantizada. Por eso el proyecto empieza con una **prueba de 1 a 2 días** (fase 0) antes de construir lo demás.

### 2.3 Lavalink no sirve para este bot

Lavalink es el motor de audio que usan casi todos los bots de música. Pero se conecta él mismo al canal de voz y **no puede recibir audio** (pedido abierto desde 2023). Un bot solo puede tener una conexión de voz por servidor, así que si Lavalink reproduce, el bot no puede oír.

Solución: el bot maneja él mismo la conexión de voz, para hablar y oír por la misma conexión. El audio de las canciones sale de **yt-dlp** y **FFmpeg**.

### 2.4 Por qué Python

- Whisper (voz a texto) y yt-dlp son de Python. Todo queda en un solo lenguaje y un solo programa.
- Pycord es hoy la librería con mejor soporte para recibir voz cifrada.
- Con Node.js tendríamos que correr Python aparte igual, para Whisper.

## 3. Arquitectura

```
Canal de voz de Discord
   │  audio cifrado de cada persona
   ▼
[1] Conexión de voz (Pycord)  ──────────────►  reproduce la música
   │  audio descifrado por usuario                     ▲
   ▼                                                    │
[2] Detector de voz (Silero VAD)                        │
   │  corta frases cuando la persona deja de hablar     │
   ▼                                                    │
[3] Voz a texto (faster-whisper, español)               │
   │  "dj ponme besos en guerra de morat"               │
   ▼                                                    │
[4] Palabra clave: ¿empieza con "DJ"? Si no, se ignora  │
   ▼                                                    │
[5] Intérprete de órdenes ◄──── mensajes de texto @DJ   │
   │  orden = PONER, búsqueda = "besos en guerra morat" │
   ▼                                                    │
[6] Buscador: YouTube Music (ytmusicapi), links YouTube,│
   │  links Spotify → nombre y artista → YouTube Music  │
   ▼                                                    │
[7] Cola y reproductor (yt-dlp + FFmpeg) ───────────────┘
```

### Piezas

| Pieza | Herramienta | Por qué |
|---|---|---|
| Discord | Pycord (commit del PR 3159) | Mejor soporte actual para recibir voz cifrada |
| Detectar cuándo alguien habla | Silero VAD (incluido en faster-whisper) | Corta frases por silencio, evita transcribir ruido |
| Voz a texto | faster-whisper, modelo `small` | Gratis, local, buen español. Funciona en CPU; una GPU NVIDIA lo acelera |
| Palabra clave | Buscar "DJ" y variantes en el texto | Simple. Si consume mucho, se cambia a openWakeWord |
| Entender órdenes | Reglas en español (expresiones regulares) | Rápido, predecible, fácil de probar |
| Buscar canciones | ytmusicapi | Busca en YouTube Music: da la canción oficial, no covers ni videos |
| Sacar audio | yt-dlp | Se actualiza muy seguido cuando YouTube cambia |
| Links de Spotify | Spotify Web API (solo datos de la canción) | Se lee nombre y artista, el audio se busca en YouTube Music |
| Audio | FFmpeg | Estándar para audio |

### Cómo se reconoce "DJ"

Whisper puede escribir "DJ" como "di jei", "dee jay", "deyei" o "yei". El bot acepta una lista de variantes, y a Whisper se le da una pista (`hotwords`) con "DJ" y nombres frecuentes. Si aun así falla mucho, se cambia la palabra a una más clara (por ejemplo "Oye DJ" o un nombre propio).

### Tiempo de respuesta esperado

| Paso | Tiempo |
|---|---|
| Esperar a que termines de hablar | 0,6 s |
| Transcribir | 0,5 a 1,5 s |
| Buscar y preparar audio | 1 a 2 s |
| **Total** | **2 a 4 s** |

## 4. Fases

Cada fase termina con algo que funciona y se puede probar en tu servidor.

### Fase 0: prueba de oído (1 a 2 días) · decide todo lo demás

- Crear la aplicación del bot en el portal de Discord.
- Bot entra a un canal de voz, recibe 10 segundos de tu voz, los guarda como WAV y los transcribe.
- Probar entrar con alguien ya hablando (es el caso que rompía otras librerías) y dejarlo 30 minutos.

**Listo cuando:** el texto transcrito es correcto en 9 de 10 intentos y el audio no se corta en 30 minutos.

**Si falla:** probar en este orden discord.py 2.7.1 con el fork `voice-recv-dave`, y luego `@discordjs/voice` de desarrollo. Si nada funciona, la versión 1.0 sale solo con texto y la voz espera una versión estable.

### Fase 1: reproductor por texto (3 a 4 días)

- Estructura del proyecto, configuración con `.env`, registros (logs).
- `@DJ ponme Besos en guerra de Morat` busca y reproduce.
- Links de YouTube.
- Cola, saltar, pausar, seguir, volumen, ver cola, salir.
- Sale solo del canal tras 5 minutos sin nadie.

**Listo cuando:** 20 canciones seguidas suenan sin cortes y todas las órdenes por texto funcionan.

### Fase 2: órdenes por voz (3 a 5 días)

- Unir la fase 0 con la fase 1.
- Separar el audio de cada persona y cortar frases por silencio.
- Palabra clave "DJ" con variantes.
- Mismas órdenes que por texto.
- Bajar el volumen de la música mientras alguien dice "DJ" (opcional, mejora mucho el reconocimiento).

**Listo cuando:** 18 de 20 órdenes habladas se ejecutan bien, con música sonando y 3 personas en el canal.

### Fase 3: Spotify y acabado (2 a 3 días)

- Links de canciones de Spotify.
- Mensajes claros cuando algo falla ("No encontré esa canción").
- Reconexión automática si Discord corta.
- Que el bot oiga solo en canales donde está, y que nadie pueda pedir que se guarde audio.

### Fase 4: calidad y versión 1.0 (2 días)

- Pruebas automáticas del intérprete de órdenes y del buscador.
- Revisión automática en GitHub en cada cambio.
- Guía de instalación completa en el README.
- Publicar versión `v1.0.0`.

**Total estimado: 2 a 3 semanas** de trabajo a ratos.

### Después de la 1.0

1. IA para frases libres ("pon algo tranquilo para estudiar"), con Claude Haiku por API o un modelo local.
2. Respuestas habladas (texto a voz).
3. Docker para correrlo en un servidor 24/7.
4. Playlists de Spotify si sus límites lo permiten.

### Estado (3 de diciembre de 2026)

| Fase | Hecho | Falta |
|---|---|---|
| 0 · oído | Oye y transcribe en canal cifrado | Prueba de 30 minutos completa y entrar con alguien hablando |
| 1 · texto | Buscar, links de YouTube, cola, saltar, pausar, seguir, volumen, salir, salir solo si el canal queda vacío | Probar 20 canciones seguidas |
| 2 · voz | Palabra «DJ», mismas órdenes, bajar música al oír «DJ» (con GPU) | Probar 18 de 20 órdenes con música y 3 personas |
| 3 · Spotify y acabado | El audio no se guarda | Links de Spotify, mejores mensajes de error, probar reconexión |
| 4 · versión 1.0 | Pruebas automáticas | Revisión en GitHub (CI, mypy), guía de instalación, `v1.0.0` |

Además del plan: reproducción automática, «la otra», «la siguiente que sea…», transcripción en GPU y aplicación de Windows con instalador (en lugar del «panel web» previsto para después de la 1.0).

### Aplicación de Windows

- Ventana con pywebview (interfaz en HTML, usa WebView2). El bot corre en un proceso aparte sin consola visible; cerrar la ventana lo apaga.
- PyInstaller genera `DJ voz.exe` y `dj-voz-bot.exe`; Inno Setup genera el instalador.
- Pendiente para compartirla con otras personas: incluir o instalar FFmpeg y Deno, revisar sus licencias, firmar el instalador (sin firma, Windows muestra una advertencia) y publicarlo como versión en GitHub.

## 5. Repositorio en GitHub

### Datos

- Repositorio: [EdgarCampos10/dj-voz](https://github.com/EdgarCampos10/dj-voz).
- Visibilidad: público.
- Licencia: MIT. Todas las librerías usadas (Pycord, yt-dlp, faster-whisper, ytmusicapi, Silero VAD) son compatibles. FFmpeg no se incluye en el repositorio: cada persona lo instala aparte.
- Aviso legal en el README: proyecto para uso personal, cada persona corre su propia copia y es responsable de cumplir los términos de YouTube, Spotify y Discord. Sin logos ni nombres de esas marcas en el nombre del bot.

### Estructura

```
dj-voz/
├── src/dj_voz/
│   ├── bot.py            # arranque y eventos de Discord
│   ├── config.py         # lee .env
│   ├── voice/
│   │   ├── receiver.py   # recibe audio por usuario
│   │   ├── vad.py        # corta frases por silencio
│   │   ├── stt.py        # voz a texto con faster-whisper
│   │   └── wakeword.py   # detecta "DJ"
│   ├── commands/
│   │   └── intents.py    # entiende órdenes en español
│   ├── music/
│   │   ├── search.py     # YouTube Music, links YouTube y Spotify
│   │   ├── player.py     # yt-dlp + FFmpeg
│   │   └── queue.py      # cola por servidor
│   └── messages.py       # textos que escribe el bot
├── tests/
├── docs/
│   ├── PLAN.md
│   └── INSTALACION.md
├── .github/
│   ├── workflows/ci.yml  # revisión y pruebas automáticas
│   └── dependabot.yml    # avisos de librerías nuevas
├── .env.example          # plantilla sin secretos
├── .gitignore            # incluye .env
├── pyproject.toml
├── README.md
├── CHANGELOG.md
└── LICENSE
```

### Forma de trabajo

- Rama `main` siempre funcionando. Cada fase en su propia rama y Pull Request.
- Mensajes de commit con formato estándar (`feat:`, `fix:`, `docs:`).
- Revisión automática en cada Pull Request: estilo (ruff), tipos (mypy) y pruebas (pytest).
- Una versión etiquetada al terminar cada fase (`v0.1.0`, `v0.2.0`...).

### Herramientas de desarrollo

- **uv** para instalar Python y las librerías. Usaremos Python 3.12: algunas librerías de voz todavía no tienen versión lista para versiones más nuevas.
- ruff, mypy, pytest.

## 6. Seguridad y privacidad

- **El token del bot nunca va al código ni al chat.** Va en `.env`, que está en `.gitignore`. Si alguna vez se sube por error, se regenera en el portal de Discord de inmediato.
- Se activa el escáner de secretos de GitHub en el repositorio.
- **El audio nunca se guarda.** Se procesa en memoria y se descarta. Solo se guarda texto de órdenes reconocidas, en los registros, y se puede apagar.
- Todo el procesamiento de voz ocurre en tu PC. Nada sale a servicios externos.
- Avisar a la gente del servidor que el bot escucha cuando está en el canal. Las reglas de Discord para desarrolladores piden informar y tener permiso al procesar voz.
- Permisos mínimos del bot: ver canales, enviar mensajes, conectar, hablar.

## 7. Riesgos

| Riesgo | Probabilidad | Qué hacemos |
|---|---|---|
| Recibir voz con DAVE se rompe | Media | Fase 0 primero; dos librerías de respaldo; modo solo texto |
| YouTube cambia algo y deja de sonar | Alta, cada pocos meses | Actualizar yt-dlp (Dependabot avisa) |
| YouTube bloquea por ir contra sus términos | Baja en uso privado | Bot solo para tus servidores, nunca como servicio público |
| Whisper entiende mal nombres de canciones | Media | Pistas a Whisper, YouTube Music corrige errores, bot confirma lo que pone, "DJ esa no" |
| Spotify bloquea apps nuevas | Alta para playlists | En la 1.0 solo canciones sueltas |
| Tu PC apagada = bot apagado | Segura | Docker y servidor después de la 1.0 |

## 8. Decisiones tomadas (3 de diciembre de 2026)

1. **Palabra clave:** "DJ". Si Whisper falla mucho en la fase 0 o 2, se cambia a "Oye DJ".
2. **Links de Spotify:** entran en la 1.0, solo canciones sueltas, en la fase 3. Requiere crear una app en Spotify.

## 9. Requisitos

| Requisito | Detalle |
|---|---|
| Python 3.12 | Instalado con uv |
| FFmpeg | Instalado en el sistema |
| Git | Para clonar el repositorio |
| Equipo | Orientativo para Whisper `small`: CPU de 4 núcleos y 8 GB de RAM; una GPU NVIDIA lo acelera |

## Anexo: proyectos revisados

| Proyecto | Qué es | Por qué no lo usamos |
|---|---|---|
| [Lavamusic](https://github.com/appujet/lavamusic) | Bot de música popular (735 estrellas) | Solo comandos; usa Lavalink |
| [BlizzBeat](https://github.com/CtrlAltSpoods/BlizzBeat) | Escribes en un canal y encola | Sin voz; usa Lavalink |
| [OpenJarvis](https://github.com/lancejames221b/openjarvis) | Asistente de voz para Discord | Asistente general, no música |
| [VenusBot](https://github.com/razzo715/VenusBot) | Música por voz | En italiano, sin uso |
| [Voice-Recognition-Discord-Bot](https://github.com/kmatic/Voice-Recognition-Discord-Bot) | Música con palabra clave | Abandonado desde 2023, sin DAVE |

## Fuentes

- [Discord: cifrado de punta a punta en todas las llamadas](https://discord.com/blog/every-voice-and-video-call-on-discord-is-now-end-to-end-encrypted)
- [discord.js #11419: DAVE sin audio](https://github.com/discordjs/discord.js/issues/11419) · [#11653: fallo al entrar con alguien hablando](https://github.com/discordjs/discord.js/issues/11653)
- [Pycord](https://github.com/Pycord-Development/pycord) · [voice-recv-dave](https://github.com/omarthailand2231/voice-recv-dave)
- [Lavalink 4.2.2](https://github.com/lavalink-devs/Lavalink/releases/tag/4.2.2) (DAVE para enviar, sin recibir)
- [LavaSrc: Spotify falla con apps nuevas en playlists](https://github.com/topi314/LavaSrc/issues)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [ytmusicapi](https://github.com/sigma67/ytmusicapi)
