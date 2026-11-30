@AGENTS.md

## Ramas en paralelo que tocan el mismo archivo

Git compara líneas consecutivas: si dos ramas que salen de `develop` agregan código en el mismo lugar de un archivo, la segunda que se mergea da conflicto aunque los cambios sean independientes (pasó con los PR #26970 y #26988 de WebService-AyC; pedido de Daniel Zanotti).
- Si un cambio va detrás de otro: hacerlos acumulativos, la segunda rama sale de la primera.
- Si las dos ramas salen de `develop`: cada una inserta su código en un lugar distinto del archivo (ej. una en la línea ~1500 y la otra desde la ~1600), nunca en el mismo punto. Vale también para el WSDL y los archivos que registran cosas en lista (rutas, `__all__`, imports, menús).
