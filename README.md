# Camera Raw MCP

Servidor MCP para que Claude edite fotos RAW con **Adobe Camera Raw** y las revele con **Photoshop**. Un solo archivo de Python, sin dependencias.

Los ajustes se escriben en el `.xmp` que acompaña a cada foto. **El RAW no se modifica** y antes de cada cambio se guarda un respaldo en `_respaldo_xmp`.

## Requisitos

- Windows, Python 3 y Photoshop con Camera Raw.
- RAW con `.xmp` aparte: NEF, NRW, CR2, CR3, CRW, ARW, RAF, ORF, RW2, PEF o SRW.

## Instalar en Claude Code

```
claude mcp add camera-raw --scope user -- python C:/ruta/camera-raw-mcp/server.py
```

## Herramientas

| Herramienta | Qué hace |
|---|---|
| `listar_fotos` | Lista los RAW de una carpeta y cuáles tienen ediciones |
| `leer_ajustes` | Lee los ajustes de una foto |
| `ajustar` | Cambia ajustes en una o varias fotos |
| `copiar_ajustes` | Copia ajustes básicos y HSL a otras fotos; no copia curvas, máscaras ni recorte |
| `listar_presets`, `guardar_preset`, `aplicar_preset` | Recetas guardadas en `presets/` |
| `analizar_estilo` | Resume cómo se editó una carpeta |
| `vista_previa` | Revela la foto y mide qué tanto está reventado o sin detalle |
| `exportar` | Exporta a JPG, TIF o PSD |
| `restaurar` | Deshace el último cambio hecho por el MCP |

## Importante

- No edites una foto abierta en la ventana de Camera Raw: al cerrarla se sobrescribe el cambio.
- El criterio de edición está en `GUIA`, al final de `server.py`. Cámbialo por el tuyo.
