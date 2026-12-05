#!/bin/sh
# Lança o Terracide no wine: ddraw do wine (wined3d) + proxy de CD áudio virtual (vcda winmm.dll)
cd "$(dirname "$0")"
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine}"
export WINEDEBUG=-all
export WINEDLLOVERRIDES="ddraw=b;d3dimm=b;winmm=n,b"
exec wine TERAWIN.EXE "$@"
