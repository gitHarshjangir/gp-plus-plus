# What GP++ is built on

The code, the 3D controller, the sounds and the pictures in this repository are GP++'s own (MIT, see [LICENSE](LICENSE)). `GP++.exe` and
the voice files also contain the work of others. Their licence texts are in the folder `licenses` of each download.

| Part | What it does here | Licence |
|---|---|---|
| [Python](https://www.python.org) 3.14 | Runs everything | PSF-2.0 |
| [Qt](https://code.qt.io) 6.12 with [PySide6](https://code.qt.io/cgit/pyside/pyside-setup.git) | Windows, text, animation | LGPL-3.0 |
| [moderngl](https://github.com/moderngl/moderngl), [glcontext](https://github.com/moderngl/glcontext) | Draws the 3D controller | MIT |
| [NumPy](https://github.com/numpy/numpy) | Arithmetic on many numbers at once | BSD-3-Clause and others |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) with [pywhispercpp](https://github.com/absadiki/pywhispercpp) | The quick listener | MIT |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | The careful listener | MIT |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | Puts all of it into one EXE | GPL-2.0, with an exception for the programs it makes |

The voice files are two speech models. The small one is inside `GP++.exe` as well:

| File | Model | Licence |
|---|---|---|
| `voice/hinglish-small-q8.bin` | [altslate/whisper-small-hinglish](https://huggingface.co/altslate/whisper-small-hinglish), `ggml-q8_0.bin` | Apache-2.0 |
| `voice/big` | [VishalG4u/hinglish-whisper-roman](https://huggingface.co/VishalG4u/hinglish-whisper-roman), `ct2-int8` | Apache-2.0 |

Both are unchanged, only the first one has another file name. `tools/put_inside.py` puts it into the EXE as it is.

Qt is used under the LGPL: you may replace it with your own build. All of the code that uses it is in this repository, and
`tools/build_exe.py` makes the EXE again with whatever Qt is installed in `.venv`.

Claude, ChatGPT, Antigravity, YouTube, Xbox, PlayStation and other names belong to their owners. GP++ is not connected with any of them.
