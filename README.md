# Índice de catálogos de Action Figure Maker

Este repositorio es el **índice oficial** de paquetes (héroes, piezas, líneas, colecciones) de
[Action Figure Maker](https://github.com/fschpp/action_figure_maker_stl). Guarda **solo metadatos**: los zips viven en los repos y los Releases
de cada autor; acá hay una carpeta por paquete con su ficha, y un bot que publica `data/index.json` en GitHub Pages. La aplicación lee ese archivo,
no este repositorio.

- **Dirección que usa la app:** `https://fschpp.github.io/afm-catalog-index/data/index.json`
- **Listar no es verificar.** Que un paquete figure acá no significa que el proyecto revisó su contenido ni su licencia: cada autor responde por lo que publica.
  La app lo avisa en la ficha y al instalar. Reclamos: [`docs/RECLAMOS.md`](https://github.com/fschpp/action_figure_maker_stl/blob/main/docs/RECLAMOS.md) del proyecto.

## Publicar un paquete (carril A: alta una sola vez, versiones sin PR)

1. En tu repo de GitHub, con `afm catalogo paquete init` y `afm catalogo paquete github OWNER/REPO` (ver la guía de publicar paquetes del proyecto), publicá un Release con
   el zip `<id>-<versión>.zip`. El workflow que deja `init` lo hace en cada push.
2. Pedí el alta **una sola vez**: `afm catalogo paquete enviar --indice fschpp/afm-catalog-index` valida tu paquete, arma `paquetes/<Autor>@<id>/` y abre el Pull Request
   (o deja la carpeta lista para copiar). Modelo: [`ejemplos/TuNombre@paquete-ejemplo/`](ejemplos/TuNombre@paquete-ejemplo).
3. El PR corre las mismas comprobaciones que el bot. Cuando se acepta, tu paquete aparece en el índice tras la siguiente corrida.
4. **Las versiones nuevas no piden PR**: etiquetás un Release en tu repo y el índice lo toma de noche (o en el próximo push). Solo abrís otro PR si cambia el listado
   (descripción, categorías, portada o repo).

Detalles en [CONTRIBUTING.md](CONTRIBUTING.md).

## Qué hace el bot

En cada push a `main` y cada noche (`.github/workflows/build-index.yml`): para cada carpeta de `paquetes/` lee los Releases del repo del autor, elige el asset
`<id>-<versión>.zip` (si no está, cualquier `.zip`; ignora borradores y deja los prerelease fuera de `latest`), lo baja (tope **100 MB**), lo pasa por la **puerta**
(`afm catalogo paquete validar --estricto`), calcula `sha256` y tamaño, genera las fichas de pieza (compatibilidad antes de descargar) y reencoda la portada
(PNG de hasta 640×360, sin metadatos). Lo que falla **no entra**: la entrada conserva su última versión buena y su `update_check` dice `error: …`. Si GitHub no
responde para ninguna entrada, no se despliega nada. Lo bloqueado (`bloqueados.json`) se retira y se publica la lista para que la app avise de lo ya instalado.

| Código | Qué revisa |
|---|---|
| IX101 | `meta.json` contra el esquema y `descripcion.md` presente |
| IX102 | el nombre `<Autor>@<id>` coincide con el `id` y con el dueño de `github` |
| IX103 | la carpeta no tiene más que `meta.json`, `descripcion.md` y `portada.png`/`.jpg` |
| IX104 | `meta.json` contra el `paquete.json` del Release (aviso; error si cambian `licencia`, `origen` o `linea`) |
| IX105 | el repo, el Release o el zip resuelven |
| IX106 | `id`, autor o `sha256` en `bloqueados.json` |
| IX107 | portada de más de 2 MB o de más de 4096 px por lado |
| IX108 | `fuente` con un host no permitido o sin `sha256` |
| PUERTA | el zip del Release no pasa la validación estricta o pesa más de 100 MB |

## Estructura

```text
paquetes/<Autor>@<id>/   meta.json · descripcion.md · portada.png|.jpg     (lo único que se edita a mano)
ejemplos/                carpeta modelo para copiar
esquemas/                JSON Schema de meta, índice, fichas y paquete (copia de los de afm)
scripts/                 validar_alta · comprobar_enlaces · construir_indice · puerta_releases · comprobar_bloqueados · salud (la lógica está en bot.py y en afm)
bloqueados.json          lo que el índice se niega a listar, con motivo y fecha
tests/                   pruebas del bot, sin red (un GitHub falso y un paquete mínimo)
```

Lo que se publica en Pages: `data/index.json`, `data/fichas/`, `data/paquetes/<Autor>@<id>/{portada.png,descripcion.md}`.

## Salud y descargas

Cada 6 horas (y en cada push) el bot comprueba que el repo, el Release y el zip de cada entrada respondan (`scripts/salud.py`, que llama a `afm catalogo salud chequear`).
Un control fallido suma un **strike**; tras 4 seguidos la entrada pasa a `inaccesible`: se oculta en «Explorar» y en la galería pero **no se borra** de `paquetes/`,
y vuelve sola con el primer control bueno. Quitar una carpeta es siempre una decisión humana (PR). Las descargas salen de la misma respuesta de Releases, con el máximo
visto por tag (el total no baja si un asset se vuelve a subir); `null` si no hay contador. El estado (`.salud/`) vive en la rama `salud`; solo la corrida programada lo
actualiza, y un push re-mide sobre una copia.

## Tener tu propio índice

Este repositorio es una **plantilla**: usá «Use this template», borrá lo de `paquetes/`, agregá tus altas y activá Pages (Settings → Pages → Source: *GitHub Actions*).
En la app, «Agregar índice…» acepta `owner/repo` o la URL de Pages. Cada índice tiene su lista de bloqueados y sus reglas.

## Puesta en marcha (una vez, por quien administra el repo)

1. Settings → Pages → Source: **GitHub Actions**.
2. Settings → General → marcar **Template repository**.
3. Proteger `main` (PR con la comprobación «Validar alta» obligatoria): las altas y los cambios a `scripts/` se revisan a mano.
4. Primera corrida: Actions → «Construir índice» → Run workflow.

Los workflows instalan `afm` desde `main` del proyecto (`AFM_REF`); fijá un tag si querés reproducibilidad.
