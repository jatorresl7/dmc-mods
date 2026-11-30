#!/bin/bash
# Da el foco a la ventana de DMC4 (KWin script)
id=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript $HOME/captures/dmc4/tools/foco.js dmc4foco)
qdbus6 org.kde.KWin /Scripting/Script$id org.kde.kwin.Script.run >/dev/null
sleep 0.5
qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript dmc4foco >/dev/null
