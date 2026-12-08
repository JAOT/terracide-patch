#!/bin/sh
# Lança o Terracide no wine: ddraw do wine (wined3d) + proxy de CD áudio virtual (vcda winmm.dll)
#
#   ./terracide.sh                     ecrã inteiro (ou o que o prefixo wine estiver configurado para fazer)
#   ./terracide.sh --window 1920x1080  numa janela: ambiente de trabalho virtual do wine só para o jogo
#
# Em janela, o jogo continua em "ecrã inteiro" dentro dessa janela, que muda de tamanho
# para a resolução escolhida em Game -> Graphics Configuration (deixa Full Screen ligado).
cd "$(dirname "$0")"
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine}"
export WINEDEBUG=-all
export WINEDLLOVERRIDES="ddraw=b;d3dimm=b;winmm=n,b"

if [ "$1" = "--window" ]; then
    size="$2"
    case "$size" in
        [0-9]*x[0-9]*) ;;
        *) echo "Uso: $0 --window LARGURAxALTURA (ex.: --window 1920x1080)" >&2; exit 1 ;;
    esac
    shift 2
    exec wine explorer "/desktop=Terracide,$size" "$(winepath -w "$PWD/TERAWIN.EXE")" "$@"
fi

exec wine TERAWIN.EXE "$@"
