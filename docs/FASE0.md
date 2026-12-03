# Fase 0: prueba de oído

## 1. Crear el bot

1. Abre <https://discord.com/developers/applications> y pulsa **New Application**. Nombre: `DJ`.
2. En **General Information**, copia el **Application ID**.
3. En **Bot**, pulsa **Reset Token** y copia el token. No lo pegues en ningún chat.
4. En **Bot**, deja apagados los tres *Privileged Gateway Intents*.
5. Opcional, para que solo tú puedas invitarlo: en **Installation** pon *Install Link* en **None** y guarda; luego en **Bot** apaga **Public Bot**.

## 2. Poner el token

En la carpeta del proyecto, abre `.env` y escribe el token después de `DISCORD_TOKEN=`.
Si `.env` no existe, cópialo de `.env.example`.

## 3. Invitar el bot

Abre este enlace cambiando `APPLICATION_ID` por el tuyo. Pide solo ver canales,
enviar mensajes, conectar y hablar.

```
https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=bot&permissions=3148800
```

## 4. Arrancar la prueba

```powershell
uv sync
```

```powershell
uv run python spikes/fase0_oido.py
```

La primera vez se descarga el modelo Whisper `small` desde Hugging Face (unos 500 MB).

## 5. Qué probar

| Prueba | Cómo | Pasa si |
|---|---|---|
| Transcripción | Entra a un canal de voz, escribe `@DJ entra` y luego `@DJ prueba` 10 veces, diciendo "DJ, ponme Besos en guerra de Morat" u otras órdenes | 9 de 10 textos correctos |
| Entrar con alguien hablando | `@DJ sal`; con alguien hablando sin parar, `@DJ entra` y `@DJ prueba` | Se oye y se transcribe |
| Duración | `@DJ largo 30`, hablando un poco cada minuto | Todos los minutos muestran audio |

Anota también cómo escribe Whisper la palabra "DJ".

Esta prueba guarda los audios en `logs/fase0/` (git los ignora). Bórralos al terminar.
Avisa a quien esté en el canal de que se le graba.

## Nota sobre Pycord

Pycord 2.8.1, la versión publicada, no puede recibir voz. El proyecto usa el commit
`673a315` del [PR 3159](https://github.com/Pycord-Development/pycord/pull/3159), todavía
sin fusionar. Cuando salga una versión con ese cambio, hay que volver a una versión publicada.
