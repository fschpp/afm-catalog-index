# Cómo pedir el alta de un paquete

El índice **no aloja** tu paquete: lo lista y lo verifica. Antes de pedir el alta:

- Tu paquete está en un repo público de GitHub y tiene al menos un Release con el zip `<id>-<versión>.zip`.
- `afm catalogo paquete validar paquete.zip --estricto` pasa sin errores ni avisos (es la misma puerta que usa el bot).
- Declaraste **licencia** y **origen** en `paquete.json` y tenés derecho a redistribuir todo lo que trae el zip. Lo que no podés redistribuir va **por referencia**
  (el paquete pide el archivo y cada persona lo aporta); ver la guía de publicar paquetes del proyecto.
- El `autor` de la carpeta es el dueño del repo de `github` (`<Autor>@<id>`).

## Pedir el alta

```bash
afm catalogo paquete enviar RUTA_DEL_PAQUETE --indice fschpp/afm-catalog-index
```

Valida, arma `paquetes/<Autor>@<id>/` (`meta.json` copiado de tu `paquete.json`, `descripcion.md` de tu README, `portada.png` de `previews/portada.png`,
hasta 2 MB) y, si tenés `gh`, abre el Pull Request. Sin `gh`, copiá a mano esa carpeta a `paquetes/` de una copia de este repo y abrí el PR.
**La carpeta no puede tener nada más** (IX103).

**Sin git ni terminal:** el [ayudante de alta](https://fschpp.github.io/afm-catalog-index/alta/) arma la carpeta en tu navegador (un .zip con `meta.json` y `descripcion.md`) y explica cómo subirla a GitHub.

## Qué pasa con el PR

`Validar alta` corre en tu PR: carpeta, esquema, portada, bloqueados, el Release de tu repo y la puerta estricta. Si falla, el mensaje dice qué corregir y con qué código.
Un PR que toca `scripts/` o `.github/` lo revisa una persona antes de correr nada con permisos.

## Después

- **Versiones nuevas:** etiquetá un Release; no hace falta otro PR. Si tu Release no pasa la puerta, el índice conserva la versión anterior y lo dice en `update_check`.
- **Cambiar el listado** (descripción, categorías, portada, repo): PR sobre tu carpeta. No se puede cambiar `licencia`, `origen` ni `linea` sin publicar antes un Release que lo diga (IX104).
- **Retirarte:** PR que borra tu carpeta. Quitar algo del índice es siempre una decisión humana; el bot nunca borra solo.
