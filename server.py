"""MCP para Adobe Camera Raw: edita los .xmp y revela con Photoshop. Sin dependencias externas."""
import base64, collections, glob, json, os, re, shutil, statistics, subprocess, sys, tempfile, time

AQUI = os.path.dirname(os.path.abspath(__file__))
PRESETS = os.path.join(AQUI, "presets")
RAW = {".nef", ".nrw", ".cr2", ".cr3", ".crw", ".arw", ".raf", ".orf", ".rw2", ".pef", ".srw"}

# nombre amigable -> (campo XMP, minimo, maximo, decimales)
CAMPOS = {
    "exposicion": ("Exposure2012", -5, 5, 2), "contraste": ("Contrast2012", -100, 100, 0),
    "altas_luces": ("Highlights2012", -100, 100, 0), "sombras": ("Shadows2012", -100, 100, 0),
    "blancos": ("Whites2012", -100, 100, 0), "negros": ("Blacks2012", -100, 100, 0),
    "textura": ("Texture", -100, 100, 0), "claridad": ("Clarity2012", -100, 100, 0),
    "borrar_neblina": ("Dehaze", -100, 100, 0), "intensidad": ("Vibrance", -100, 100, 0),
    "saturacion": ("Saturation", -100, 100, 0), "temperatura": ("Temperature", 2000, 50000, 0),
    "matiz": ("Tint", -150, 150, 0), "nitidez": ("Sharpness", 0, 150, 0), "mascara_nitidez": ("SharpenEdgeMasking", 0, 100, 0),
    "ruido_luminancia": ("LuminanceSmoothing", 0, 100, 0), "ruido_color": ("ColorNoiseReduction", 0, 100, 0),
    "vineta": ("PostCropVignetteAmount", -100, 100, 0), "grano": ("GrainAmount", 0, 100, 0),
    "perfil_lente": ("LensProfileEnable", 0, 1, 0),
}
for _es, _en in {"rojo": "Red", "naranja": "Orange", "amarillo": "Yellow", "verde": "Green", "aguamarina": "Aqua",
                 "azul": "Blue", "purpura": "Purple", "magenta": "Magenta"}.items():
    for _p, _q in {"tono": "Hue", "saturacion": "Saturation", "luminancia": "Luminance"}.items():
        CAMPOS[f"{_p}_{_es}"] = (f"{_q}Adjustment{_en}", -100, 100, 0)
SIN_SIGNO = {"Temperature", "Sharpness", "SharpenEdgeMasking", "LuminanceSmoothing", "ColorNoiseReduction", "GrainAmount", "LensProfileEnable"}
WB = {"temperatura", "matiz"}

XMP_NUEVO = """<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/"
    xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/"
   photoshop:SidecarForExtension="%s"
   crs:Version="12.4"
   crs:ProcessVersion="11.0"
   crs:WhiteBalance="As Shot"
   crs:HasSettings="True"
   crs:AlreadyApplied="False">
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
"""


class Falla(Exception):
    """Error explicable al usuario."""


# ---------- archivos ----------
def raw(foto):
    foto = os.path.abspath(foto)
    if os.path.splitext(foto)[1].lower() not in RAW:
        raise Falla(f"No es un RAW con .xmp aparte: {foto}")
    if not os.path.isfile(foto):
        raise Falla(f"No existe: {foto}")
    return foto


def ruta_xmp(foto):
    return os.path.splitext(foto)[0] + ".xmp"


def leer(foto):
    x = ruta_xmp(foto)
    if not os.path.exists(x):
        return None
    with open(x, encoding="utf-8", newline="") as f:
        return f.read()


def cabecera(t):
    """Etiqueta de apertura del bloque principal: ahi estan los ajustes, no en crs:Look."""
    m = re.search(r"<rdf:Description\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", t)
    if not m or "camera-raw-settings" not in m.group(0):
        raise Falla("El .xmp no tiene ajustes de Camera Raw con un formato que reconozca; no lo toco")
    return m


def atributo(cab, campo):
    m = re.search(r"\bcrs:" + campo + r"=\"([^\"]*)\"", cab)
    return m.group(1) if m else None


def ajustes_de(t):
    cab, r = cabecera(t).group(0), {}
    for n, (c, *_) in CAMPOS.items():
        v = atributo(cab, c)
        if v is not None:
            r[n] = float(v)
    if atributo(cab, "WhiteBalance"):
        r["balance_blancos"] = atributo(cab, "WhiteBalance")
    return r


def poner(cab, campo, valor):
    nuevo = f'crs:{campo}="{valor}"'
    cab, n = re.subn(r"\bcrs:" + campo + r"=\"[^\"]*\"", nuevo, cab, count=1)
    if not n:
        fin = "/>" if cab.endswith("/>") else ">"
        cab = cab[:-len(fin)] + "\n   " + nuevo + fin
    return cab


def validar(ajustes):
    if not isinstance(ajustes, dict) or not ajustes:
        raise Falla("Faltan los ajustes")
    for n, v in ajustes.items():
        if n not in CAMPOS:
            raise Falla(f"Ajuste desconocido: {n}. Validos: {', '.join(CAMPOS)}")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise Falla(f"{n} debe ser un numero")


def calcular(foto, ajustes, relativo=False):
    """Devuelve (texto nuevo, cambios) sin escribir nada."""
    t = leer(foto)
    if t is None:
        t = XMP_NUEVO % os.path.splitext(foto)[1][1:].upper()
    m = cabecera(t)
    cab, antes, cambios = m.group(0), ajustes_de(t), {}
    for n, v in ajustes.items():
        campo, lo, hi, dec = CAMPOS[n]
        if relativo:
            if n in WB and n not in antes:
                raise Falla(f"{os.path.basename(foto)}: su balance es el de la camara y el .xmp no trae el valor; "
                            "da temperatura y matiz absolutos")
            v = antes.get(n, 0) + v
        elif not lo <= v <= hi:
            raise Falla(f"{n}={v} fuera de rango ({lo} a {hi})")
        v = round(max(lo, min(hi, v)), dec)
        s = f"{v:.{dec}f}"
        if v > 0 and campo not in SIN_SIGNO:
            s = "+" + s
        cab = poner(cab, campo, s)
        cambios[n] = [antes.get(n), v]
    if WB & set(ajustes):
        falta = [n for n in WB if n not in antes and n not in ajustes]
        if falta:
            raise Falla(f"{os.path.basename(foto)}: da tambien {falta[0]}, el .xmp no lo trae")
        cab = poner(cab, "WhiteBalance", "Custom")
    cab = poner(cab, "HasSettings", "True")
    return t[:m.start()] + cab + t[m.end():], cambios


def respaldar(foto):
    d = os.path.join(os.path.dirname(foto), "_respaldo_xmp")
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, f"{os.path.basename(foto)}.{time.time_ns()}")
    x = ruta_xmp(foto)
    if os.path.exists(x):
        shutil.copy2(x, base + ".xmp")
    else:
        open(base + ".sinxmp", "w").close()


def escribir(foto, texto):
    respaldar(foto)
    x = ruta_xmp(foto)
    with open(x + ".tmp", "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    os.replace(x + ".tmp", x)


def lote(fotos, ajustes, relativo=False):
    if not fotos:
        raise Falla("No diste fotos")
    validar(ajustes)
    fotos = list(dict.fromkeys(raw(f) for f in fotos))
    listos = [(f, *calcular(f, ajustes, relativo)) for f in fotos]  # si una falla, no se escribe ninguna
    for f, texto, _ in listos:
        escribir(f, texto)
    return {"editadas": len(listos), "cambios_antes_despues": {os.path.basename(f): c for f, _, c in listos[:20]}}


def raws_en(carpeta):
    if not os.path.isdir(carpeta):
        raise Falla(f"No existe la carpeta: {carpeta}")
    return sorted(e.path for e in os.scandir(carpeta)
                  if e.is_file() and os.path.splitext(e.name)[1].lower() in RAW)


# ---------- Photoshop ----------
JSX = r"""
(function () {
  var P = %s, out = [], dlg = app.displayDialogs, un = app.preferences.rulerUnits;
  app.displayDialogs = DialogModes.NO; app.preferences.rulerUnits = Units.PIXELS;
  try {
    for (var i = 0; i < P.trabajos.length; i++) {
      var d = null, j = P.trabajos[i];
      try {
        d = app.open(new File(j.entrada));
        var w = d.width.as("px"), h = d.height.as("px"), m = Math.max(w, h);
        if (P.lado && m > P.lado) {
          if (w >= h) d.resizeImage(UnitValue(P.lado, "px"), null, null, ResampleMethod.BICUBICSHARPER);
          else d.resizeImage(null, UnitValue(P.lado, "px"), null, ResampleMethod.BICUBICSHARPER);
        }
        var o;
        if (P.formato == "jpg") {
          d.convertProfile("sRGB IEC61966-2.1", Intent.RELATIVECOLORIMETRIC, true, true);
          d.bitsPerChannel = BitsPerChannelType.EIGHT;
          o = new JPEGSaveOptions(); o.quality = P.calidad; o.embedColorProfile = true;
        } else if (P.formato == "tif") { o = new TiffSaveOptions(); o.embedColorProfile = true; o.imageCompression = TIFFEncoding.TIFFLZW; }
        else { o = new PhotoshopSaveOptions(); o.embedColorProfile = true; }
        if (P.enfoque) {
          if (d.bitsPerChannel != BitsPerChannelType.EIGHT) d.bitsPerChannel = BitsPerChannelType.EIGHT;
          d.activeLayer.applyUnSharpMask(P.enfoque[0], P.enfoque[1], P.enfoque[2]);
        }
        var med = "";
        if (P.medir) {
          var b = 0, n = 0, tot = 0;
          for (var c = 0; c < d.channels.length; c++) {
            var g = d.channels[c].histogram, s = 0;
            for (var q = 0; q < 256; q++) s += g[q];
            tot = s; b = Math.max(b, g[255] / s); n = Math.max(n, g[0] / s);
          }
          med = " " + (b * 100).toFixed(2) + " " + (n * 100).toFixed(2);
        }
        d.saveAs(new File(j.salida), o, true, Extension.LOWERCASE);
        out.push("OK" + med);
      } catch (e) { out.push("ERROR " + e.message); }
      finally { if (d) d.close(SaveOptions.DONOTSAVECHANGES); }
    }
  } finally { app.displayDialogs = dlg; app.preferences.rulerUnits = un; }
  return out.join("\n");
})();
"""
PS1 = ("param($jsx) $ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
       "$p=New-Object -ComObject Photoshop.Application; $p.DoJavaScriptFile($jsx)")


def photoshop(trabajos, formato, lado, calidad, medir=False, enfoque=None):
    with tempfile.TemporaryDirectory(prefix="crmcp_") as tmp:
        datos = {"trabajos": [{"entrada": a.replace("\\", "/"), "salida": b.replace("\\", "/")} for a, b in trabajos],
                 "formato": formato, "lado": lado, "calidad": calidad, "medir": medir, "enfoque": enfoque}
        jsx, ps1 = os.path.join(tmp, "t.jsx"), os.path.join(tmp, "t.ps1")
        with open(jsx, "w", encoding="ascii") as f:
            f.write(JSX % json.dumps(datos))
        with open(ps1, "w", encoding="ascii") as f:
            f.write(PS1)
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", ps1, jsx],
                               capture_output=True, stdin=subprocess.DEVNULL, timeout=120 + 60 * len(trabajos),
                               creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise Falla("Photoshop no respondio. Cierra cualquier ventana de Camera Raw o dialogo abierto y reintenta")
        if r.returncode:
            raise Falla("Photoshop fallo: " + r.stderr.decode("utf-8", "replace").strip()[:500])
        return r.stdout.decode("utf-8", "replace").strip().splitlines()


# ---------- herramientas ----------
def listar_fotos(carpeta):
    fs = raws_en(carpeta)
    con = [f for f in fs if os.path.exists(ruta_xmp(f))]
    return {"total": len(fs), "con_xmp": len(con), "sin_xmp": len(fs) - len(con),
            "fotos": [{"foto": f, "xmp": os.path.exists(ruta_xmp(f))} for f in fs]}


def leer_ajustes(foto):
    t = leer(raw(foto))
    if t is None:
        return "Sin .xmp: la foto no tiene ediciones guardadas"
    a = ajustes_de(t)
    return {k: v for k, v in a.items() if v != 0}


def ajustar(fotos, ajustes, relativo=False):
    return lote(fotos, ajustes, relativo)


def copiar_ajustes(origen, destinos, incluir_balance=False):
    t = leer(raw(origen))
    if t is None:
        raise Falla("La foto de origen no tiene .xmp")
    a = {k: v for k, v in ajustes_de(t).items() if k in CAMPOS and (incluir_balance or k not in WB)}
    if incluir_balance and not WB <= set(a):
        raise Falla("El origen no trae temperatura y matiz en su .xmp")
    return lote(destinos, a)


def ruta_preset(nombre):
    if not re.fullmatch(r"[\w\- ]{1,60}", nombre):
        raise Falla("Nombre de preset invalido: usa letras, numeros, espacios y guiones")
    return os.path.join(PRESETS, nombre + ".json")


def listar_presets():
    r = {}
    for f in sorted(glob.glob(os.path.join(glob.escape(PRESETS), "*.json"))):
        with open(f, encoding="utf-8") as h:
            r[os.path.basename(f)[:-5]] = json.load(h)
    return r


def guardar_preset(nombre, ajustes, descripcion="", reemplazar=False):
    validar(ajustes)
    for n, v in ajustes.items():
        if not CAMPOS[n][1] <= v <= CAMPOS[n][2]:
            raise Falla(f"{n}={v} fuera de rango")
    p = ruta_preset(nombre)
    if os.path.exists(p) and not reemplazar:
        raise Falla("Ya existe ese preset; usa reemplazar=true para cambiarlo")
    os.makedirs(PRESETS, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"descripcion": descripcion, "ajustes": ajustes}, f, ensure_ascii=False, indent=1)
    return f"Preset guardado: {nombre}"


def aplicar_preset(nombre, fotos):
    p = ruta_preset(nombre)
    if not os.path.exists(p):
        raise Falla(f"No existe. Hay: {', '.join(listar_presets())}")
    with open(p, encoding="utf-8") as f:
        return lote(fotos, json.load(f)["ajustes"])


def analizar_estilo(carpeta):
    vals, combos, n = collections.defaultdict(list), collections.defaultdict(list), 0
    for f in raws_en(carpeta):
        t = leer(f)
        if t is None:
            continue
        a = {k: v for k, v in ajustes_de(t).items() if k in CAMPOS}
        n += 1
        for k, v in a.items():
            vals[k].append(v)
        combos[tuple((k, v) for k, v in a.items() if v and k not in WB)].append(os.path.basename(f))
    return {"fotos_editadas": n,
            "ajustes": {k: {"usado_en": sum(1 for x in v if x), "min": min(v), "mediana": statistics.median(v), "max": max(v)}
                        for k, v in vals.items() if any(v)},
            "recetas_mas_usadas": [{"fotos": len(f), "ejemplo": f[0], "ajustes": dict(c)}
                                   for c, f in sorted(combos.items(), key=lambda x: -len(x[1]))[:8]]}


def vista_previa(foto, lado=1200):
    foto = raw(foto)
    if not 200 <= lado <= 2000:
        raise Falla("lado debe estar entre 200 y 2000")
    with tempfile.TemporaryDirectory(prefix="crmcp_") as tmp:
        s = os.path.join(tmp, "previa.jpg")
        r = photoshop([(foto, s)], "jpg", lado, 8, True)
        if not os.path.exists(s):
            raise Falla("No se pudo revelar: " + " ".join(r))
        _, luces, negros = r[0].split()
        texto = (f"Pixeles al tope en el canal mas cargado: {luces}% en 255 (reventado), {negros}% en 0 (sin detalle). "
                 "Es de toda la imagen: mira si cae en piel o vestido, o solo en cielo y fondo.")
        with open(s, "rb") as f:
            return [{"type": "text", "text": texto}, {"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(f.read()).decode()}]


def exportar(fotos, carpeta_salida, formato="jpg", lado_largo=0, calidad=10, sobrescribir=False, enfoque_pantalla=False):
    if formato not in ("jpg", "tif", "psd"):
        raise Falla("formato: jpg, tif o psd")
    if not 0 <= calidad <= 12 or lado_largo < 0:
        raise Falla("calidad va de 0 a 12 y lado_largo no puede ser negativo")
    fotos = list(dict.fromkeys(raw(f) for f in fotos))
    salida = os.path.abspath(carpeta_salida)
    tr = [(f, os.path.join(salida, os.path.splitext(os.path.basename(f))[0] + "." + formato)) for f in fotos]
    if len({b.lower() for _, b in tr}) < len(tr):
        raise Falla("Hay fotos con el mismo nombre en carpetas distintas; exportalas por separado")
    ya = [b for _, b in tr if os.path.exists(b)]
    if ya and not sobrescribir:
        raise Falla(f"Ya existen {len(ya)} archivos, por ejemplo {ya[0]}. Usa otra carpeta o sobrescribir=true")
    os.makedirs(salida, exist_ok=True)
    r = photoshop(tr, formato, lado_largo, calidad, enfoque=[60, 0.8, 3] if enfoque_pantalla else None)
    mal = {os.path.basename(a): x for (a, _), x in zip(tr, r) if x != "OK"}
    return {"exportadas": r.count("OK"), "pedidas": len(tr), "errores": mal, "carpeta": salida}


def restaurar(fotos):
    r = {}
    for foto in map(raw, fotos):
        d = os.path.join(os.path.dirname(foto), "_respaldo_xmp")
        bs = sorted(glob.glob(os.path.join(glob.escape(d), glob.escape(os.path.basename(foto)) + ".*xmp")))
        if not bs:
            r[os.path.basename(foto)] = "sin respaldo"
            continue
        b, x = bs[-1], ruta_xmp(foto)
        if b.endswith(".sinxmp"):
            if os.path.exists(x):
                os.remove(x)
        else:
            shutil.copy2(b, x)
        os.remove(b)
        r[os.path.basename(foto)] = "restaurada a la version anterior"
    return r


S, B, N = {"type": "string"}, {"type": "boolean"}, {"type": "integer"}
FS = {"type": "array", "items": S, "description": "Rutas completas de los RAW"}
AJ = {"type": "object", "additionalProperties": False,
      "properties": {n: {"type": "number", "description": f"{lo} a {hi}"} for n, (_, lo, hi, _d) in CAMPOS.items()}}
HERRAMIENTAS = {
    "listar_fotos": (listar_fotos, "Lista los RAW de una carpeta y cuales ya tienen ediciones (.xmp).", {"carpeta": S}, ["carpeta"]),
    "leer_ajustes": (leer_ajustes, "Lee los ajustes de Camera Raw distintos de cero de una foto.", {"foto": S}, ["foto"]),
    "ajustar": (ajustar, "Cambia ajustes de Camera Raw en una o varias fotos. relativo=true suma al valor actual. Respalda antes el .xmp.",
                {"fotos": FS, "ajustes": AJ, "relativo": B}, ["fotos", "ajustes"]),
    "copiar_ajustes": (copiar_ajustes, "Copia los ajustes basicos y HSL de una foto a otras. No copia curvas, mascaras ni recorte.",
                       {"origen": S, "destinos": FS, "incluir_balance": B}, ["origen", "destinos"]),
    "listar_presets": (listar_presets, "Muestra las recetas guardadas, incluidas las del estilo del fotografo.", {}, []),
    "guardar_preset": (guardar_preset, "Guarda una receta de ajustes.",
                       {"nombre": S, "ajustes": AJ, "descripcion": S, "reemplazar": B}, ["nombre", "ajustes"]),
    "aplicar_preset": (aplicar_preset, "Aplica una receta a varias fotos. Respalda antes el .xmp.", {"nombre": S, "fotos": FS}, ["nombre", "fotos"]),
    "analizar_estilo": (analizar_estilo, "Resume como edita el fotografo a partir de los .xmp de una carpeta.", {"carpeta": S}, ["carpeta"]),
    "vista_previa": (vista_previa, "Revela la foto en Photoshop con sus ajustes actuales y devuelve la imagen. Usala tras ajustar para revisar.",
                     {"foto": S, "lado": N}, ["foto"]),
    "exportar": (exportar, "Revela y exporta con Photoshop a jpg, tif o psd. lado_largo=0 conserva el tamano. enfoque_pantalla=true aplica al final una mascara de enfoque suave. Mejor en tandas de 20 o menos.",
                 {"fotos": FS, "carpeta_salida": S, "formato": {"type": "string", "enum": ["jpg", "tif", "psd"]},
                  "lado_largo": N, "calidad": N, "sobrescribir": B, "enfoque_pantalla": B}, ["fotos", "carpeta_salida"]),
    "restaurar": (restaurar, "Deshace el ultimo cambio hecho por este MCP en cada foto.", {"fotos": FS}, ["fotos"]),
}
GUIA = """Edita fotos RAW con Camera Raw. Los cambios van al .xmp; el RAW no se toca.
Flujo: leer_ajustes o vista_previa, ajustar o aplicar_preset, vista_previa para revisar, exportar.
No edites una foto que este abierta en la ventana de Camera Raw: al cerrarla sobrescribiria el cambio.
Criterio del fotografo: cada foto se edita segun lo que pide la imagen; las recetas son punto de partida, no regla.
1. Caras bien iluminadas y bien expuestas: es la prioridad.
2. Nada reventado ni sobreexpuesto, sobre todo piel y vestido blanco.
3. Le gusta la nitidez, sin halos ni ruido.
Suele recuperar altas luces, levantar sombras como luz general y bajar negros para conservar contraste.
Si los blancos estan casi reventados y la cara oscura, no subas exposicion: usa luminancia_naranja y sombras.
luminancia_naranja NO va en todas: solo si la cara lo pide, y con cuidado en piel clara o ya al sol, que se lava.
Respeta el balance de blancos de la camara (Nikon): no toques temperatura ni matiz salvo que lo pida o haya una dominante clara.
Revisa cada foto con vista_previa antes y despues; no apliques una receta a un lote de luz distinta sin mirar."""


def atender(m):
    met, p = m.get("method"), m.get("params") or {}
    if met == "initialize":
        return {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "camera-raw", "version": "1.0.0"}, "instructions": GUIA}
    if met == "ping":
        return {}
    if met == "tools/list":
        return {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": pr, "required": rq}}
                          for n, (_, d, pr, rq) in HERRAMIENTAS.items()]}
    if met == "tools/call":
        try:
            if p.get("name") not in HERRAMIENTAS:
                raise Falla("Herramienta desconocida")
            r = HERRAMIENTAS[p["name"]][0](**(p.get("arguments") or {}))
            if not (isinstance(r, list)):
                r = [{"type": "text", "text": r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, indent=1)}]
            return {"content": r}
        except Exception as e:
            texto = str(e) if isinstance(e, Falla) else f"{type(e).__name__}: {e}"
            return {"content": [{"type": "text", "text": texto}], "isError": True}
    raise KeyError(met)


def main():
    for linea in sys.stdin.buffer:
        if not linea.strip():
            continue
        try:
            m = json.loads(linea)
        except ValueError:
            continue
        if "id" not in m or "method" not in m:
            continue
        r = {"jsonrpc": "2.0", "id": m["id"]}
        try:
            r["result"] = atender(m)
        except KeyError:
            r["error"] = {"code": -32601, "message": "Metodo no soportado"}
        sys.stdout.buffer.write(json.dumps(r, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
