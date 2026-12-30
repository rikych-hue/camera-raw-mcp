<div align="center">

# 📷 CAMERA RAW MCP

## Edita tus fotos RAW platicando

![Ejemplo de conversación](docs/portada.png)

**Le dices a Claude qué quieres, él mueve los controles de Camera Raw, mira cómo quedó y corrige.**

</div>

---

## ¿Qué hace?

Conecta a Claude con **Adobe Camera Raw** y **Photoshop**. Ajusta exposición, luces, sombras, color y nitidez, revela la foto para revisarla y la exporta.

**Tu RAW nunca se modifica:** los ajustes van en el `.xmp` y antes de cada cambio se guarda un respaldo.

## ¿Por qué es divertido?

Porque hablas como fotógrafo, no como programador: *"levanta la cara sin quemar el vestido"*. Y puede estudiar una carpeta que ya editaste para aprender **tu** estilo.

## ¿Y para qué sirve?

- Avanzar rápido en bodas y eventos con muchas fotos.
- Mantener el mismo estilo en toda la entrega.
- Detectar zonas reventadas antes de entregar.
- Deshacer: cada cambio se puede regresar.

Es un solo archivo de Python, sin dependencias.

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

## Créditos

Photoshop y Camera Raw son de Adobe; Claude es de Anthropic. Proyecto independiente. **Detalles en [CREDITOS.md](CREDITOS.md).**

## Licencia

Lo propio de este proyecto se comparte con licencia [MIT](LICENSE), de Rpower: puedes usarlo, cambiarlo y compartirlo conservando el aviso de autoría. Las piezas de otras personas conservan su propia licencia: ver [CREDITOS.md](CREDITOS.md).
