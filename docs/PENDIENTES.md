# Pendientes de la prueba del 3 dic 2026

## Estado (4 dic): aplicado e instalado, falta probar en Discord

| Arreglo | Estado |
|---|---|
| Coma tras el verbo y comas en la búsqueda | Hecho |
| Aviso «Di: DJ, ponme …» cuando no entiende | Hecho |
| Unir la orden cortada por una pausa ("DJ… ponme" + canción), plazo de 6 s | Hecho |
| Revisar el inicio de cada frase y dar prioridad a las que dicen "DJ" (`turns.py`) | Hecho |
| La charla solo se transcribe si no hay nada más; una frase en espera por persona, 5-6 s | Hecho |
| Whisper sin reintentos; ruido y silencio filtrados antes (0,01 s) | Hecho |
| Seguir escuchando mientras se busca una canción | Hecho |
| Informe con tiempos de transcripción, fila y frases tiradas | Hecho |
| Aceptar la orden al mencionar el rol | No se puede: Discord no entrega el texto sin el intent de contenido |
| Detector aparte para "DJ" | Solo si lo anterior no basta |
| Búsqueda corta en Whisper (`beam_size=1`) | Descartado: reconocía peor el inicio sin ganar tiempo |

La charla ya no se descarta sin más si su inicio no dice "DJ": se transcribe cuando hay hueco, porque el
inicio a veces se reconoce mal. Con mucho atraso, una orden cuyo inicio falle todavía puede perderse.

Medido con la GPU libre sobre grabaciones de la fase 0: 0,4 a 0,65 s por transcripción. Falta medir
jugando.

Simulación por el bucle del bot, con grabaciones de tres voces solapadas: 7 de 7 órdenes cumplidas,
16 transcripciones (media 0,4 s, máxima 0,8 s), ninguna tirada. No sustituye la prueba en Discord.

### Con música no respondía (registro completo, hasta las 00:11)

| Tramo | Frases por 5 min | Descartadas |
|---|---|---|
| Con música, 23:15 a 23:35 | 95 a 132 | 72 a 142 por tramo |
| Tras pausar (23:50:16), 23:55 a 00:10 | 96 a 114 | 0 |

Con carga de voz parecida, los descartes paran al pausar. En la versión instalada, solo con música se
lanzaba una revisión aparte por cada frase, sin límite, que competía con la fila principal por Whisper y
por los hilos. Es la explicación más probable; en el código nuevo esas revisiones van en la misma fila.
No se sabe si Fortnite seguía abierto en todo el tramo en pausa. Falta confirmarlo reinstalado, jugando
y con música.

### Órdenes mezcladas con charla (instalado, falta probar en Discord)

- "DJ" en medio de una frase cuenta si lo que sigue es una orden; la última gana (correcciones).
- Titubeos entre "DJ" y la orden ("eh", "a ver", "me puedes") se ignoran.
- "salta. Oye, cúbreme": la orden es la primera frase.
- Búsqueda: si el primer resultado no encaja, se elige el que tenga título completo y artista dichos
  (`music.pick`).
- Cada persona llega en su propio audio; otra voz solo se mezcla si entra por el mismo micrófono.

Límites: pedir una canción por su letra o descripción con charla detrás puede traer otra ("la niña que
quería ser futbolista güey me mataron"). Charla pegada a una orden sin pausa ni punto ("DJ salta oye")
no se entiende. Una orden con "DJ" a mitad de frase no gana prioridad si el "DJ" queda fuera del primer
segundo.

Lo que sigue es el análisis original, anterior a estos cambios.

Sesión de unos 76 min, tres personas, jugando Fortnite en la misma PC donde corre el bot (GTX 1650, 4 GB).
Copia del registro: `logs/dj-prueba-2.log` (no se sube al repo), tomada a las 23:49.

## Lo que muestra el registro

| Dato | Valor |
|---|---|
| Frases cortadas | ~1500 |
| Descartadas "por antigua" (más de 20 s esperando) | 746 (la mitad) |
| Órdenes de voz atendidas | 6, todas de una persona |
| Hueco sin ninguna orden reconocida | 22:34 a 23:34 |
| Tiempo estimado por frase | ~6 s (en pruebas sin juego: 0,45 s) |
| Audio y descifrado de las tres personas | llega bien; los fallos (23, 21, 0) no crecen tras entrar |

## 1. Escucha pero descarta por antigua

Llegan más frases de las que se alcanzan a transcribir y la fila se atrasa. Al pasar 20 s se tiran,
incluidas las que decían "DJ".

- Todas las frases de todos van a una sola fila, una por una (`bot.py`, `_understand`).
- Con música sonando, cada frase larga se transcribe **dos veces**: el inicio para bajar el volumen
  (`_duck_if_called`) y luego entera. Ambas usan el mismo candado.
- Transcribir está ~13 veces más lento que en las pruebas. Causa probable (no medida): Fortnite compite
  por la GPU. Otra posible: Whisper reintenta varias veces con audio ruidoso.
- Una persona manda mucho audio (1984 s, 659 frases): micrófono abierto o ruido.

## 2. Baja el volumen muy tarde

El aviso necesita 1,1 s de audio, luego espera su turno detrás de la transcripción en curso y después
transcribe. Con la fila atrasada baja segundos tarde.

## 3. Con música no entiende; hay que pausar

- En pausa no hay revisión de inicios, así que la carga baja a la mitad. Encaja con lo observado.
- Hipótesis sin comprobar: la música se cuela por algún micrófono, la frase no se corta y "DJ" queda en
  medio. Solo se acepta al principio (`intents.py`, `strip_wake_word`).

## 4. Nombres largos o varios artistas: "No entendí"

Causa comprobada con el parser actual: Whisper pone una coma tras el verbo cuando hay una pausa
("ponme, yochi…") y `_PLAY` en `intents.py` exige un espacio. Pasa más con nombres largos porque se duda
antes de decirlos. La búsqueda no es el problema: sin las comas, el primer resultado fue el correcto.

| Frase transcrita | Hoy | Sin comas, primer resultado |
|---|---|---|
| DJ, ponme, yochi, de arcángel, de la ghetto, de Jowell y Randy | No entendí | Yoshi, de Arcángel, De La Ghetto, Jowell & Randy |
| DJ, ponme, si en tu mente estuve de Nesquite | No entendí | Si En Tu Mente Estuve, de Nsqk |
| DJ, pon, siento mente, estuve de Nesquite. | No entendí | Si En Tu Mente Estuve, de Nsqk |
| DJ, ponme si pudiera de la original banda el Limón. | Funciona | Si Pudiera |

Arreglo:

- Aceptar coma, punto o dos puntos entre el verbo y la canción (`_PLAY`).
- Quitar comas sueltas de lo que se busca. Los "de X, de Y y de Z" se pueden dejar.
- Añadir estas frases como pruebas en `tests/test_intents.py`.

## 5. Frases sin verbo o cortadas

- "DJ, si en tu mente estuve de nesquite" y "DJ, sientamente estuve de Nesquid": sin "pon" no se
  entiende. No conviene buscar cualquier frase (se pondrían canciones por charla). Mejor responder
  con la pista: «Di: DJ, ponme …».
- "DJ, me" y "DJ.": parece que la frase se cortó en una pausa (se cierra a los 0,7 s de silencio) y el
  resto se perdió por no empezar con "DJ". Sin comprobar. Arreglo posible: si llega "DJ" solo o a
  medias, unir la siguiente frase de esa persona, o esperar más silencio en las que empiezan con "DJ".

## 6. Mencionar el rol

"@DJ pausa" con el rol en vez del usuario solo responde un aviso. Se podría aceptar como orden.

## Fallo "solo escucha a uno"

No se repitió como falta de audio: llegó voz de las tres. Posible explicación (no confirmada): las órdenes
de las otras dos se perdieron en los descartes. El registro de la prueba anterior tiene 86 descartes.

## Arreglos propuestos, en orden

0. Coma tras el verbo (punto 4): pequeño, causa comprobada, va primero.
1. Transcribir primero solo el inicio de cada frase y seguir únicamente si dice "DJ". Quita la doble carga
   y deja de gastar tiempo en conversación normal.
2. Whisper sin reintentos y con búsqueda corta (`temperature=0`, `beam_size=1`).
3. Fila que atienda una frase pendiente por persona y tire lo viejo antes (unos 5 s).
4. Filtrar ruido y silencio antes de llamar a Whisper.
5. Registrar cuánto tarda cada transcripción y cuántas frases esperan, para confirmar la causa.
6. Si aún no alcanza: un detector de palabra clave aparte para "DJ", que no use Whisper.

## Mientras tanto, sin cambiar código

Probar el modelo `base` en la app (apagar y encender el bot). Debería ir más rápido, con algo menos de
precisión. Encender borra el registro.
