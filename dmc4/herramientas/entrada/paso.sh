#!/bin/bash
# paso.sh <nombre> teclas... : pulsa teclas y hace captura de pantalla
S=/tmp/claude-1000/-home-jaime/ae36959e-e46a-4714-8645-78b25feaf52e/scratchpad
n=$1; shift
$HOME/captures/dmc4/tools/foco.sh; python3 $HOME/captures/dmc4/tools/teclas.py "$@"
spectacle -b -n -f -o $S/$n.png 2>/dev/null; sleep 1.5
python3 -c "from PIL import Image;Image.open('$S/$n.png').convert('RGB').resize((960,540)).save('$S/$n.jpg')" 2>/dev/null || $HOME/captures/dmc5/teacher/.venv/bin/python -c "from PIL import Image;Image.open('$S/$n.png').convert('RGB').resize((960,540)).save('$S/$n.jpg')"
