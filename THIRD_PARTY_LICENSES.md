# Licencias de terceros

## Phosphor Icons

Los iconos del menú y de las tarjetas (`app/views/UI/iconos_phosphor.py`) son de la familia Phosphor, en su estilo
"duotone": <https://phosphoricons.com>, repositorio <https://github.com/phosphor-icons/core>.

```
MIT License

Copyright (c) 2023 Phosphor Icons

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Voz de Jarvis (Piper)

La voz es el modelo **es_ES-davefx-medium** del proyecto Piper (<https://github.com/rhasspy/piper>, voces en
<https://huggingface.co/rhasspy/piper-voices>), dedicado al dominio público con licencia **CC0**. Se ejecuta con
**onnxruntime** (MIT, Microsoft) y se reproduce con **sounddevice** (MIT). La conversión de texto a fonemas es propia
(`app/services/fonemas_es.py`); no se usa espeak-ng (GPL) ni el paquete `piper-tts` (GPL-3). El archivo del modelo
(`modelos/voz/`, 63 MB) no está en git: se instala aparte.
