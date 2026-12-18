# Manera manual (Maquina fisica)
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    from rich import box
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table

    HAS_RICH = True
except ImportError:
    HAS_RICH = False

try:
    from PIL import Image, ImageDraw, ImageFont

    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import tkinter as tk
    from tkinter import filedialog

    HAS_TK = True
except ImportError:
    HAS_TK = False


DEFAULT_IMAGE_NAME = "CHECK_MD5.png"


@dataclass
class ValidationResult:
    archivo: str
    fecha: str
    bytes_info: str
    md5_esperado: str
    md5_actual: str
    estado: str  # "OK" | "MISMATCH" | "MISSING" | "EXTRA"


def obtener_directorio_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def calcular_md5(ruta_archivo: Path, chunk_size: int = 65536) -> str:
    hasher = hashlib.md5()
    with ruta_archivo.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest().lower()


def seleccionar_csv_interactivo(base_dir: Path) -> Path:
    if HAS_TK:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        seleccion = filedialog.askopenfilename(
            title="Selecciona el archivo CSV a validar",
            initialdir=str(base_dir),
            filetypes=[("Archivos CSV", "*.csv"), ("Todos los archivos", "*.*")],
        )
        root.destroy()
        if seleccion:
            return Path(seleccion)

    while True:
        nombre = (
            input(f"Ingresa el nombre o ruta del .csv (carpeta actual: {base_dir}): ")
            .strip()
            .strip('"')
        )
        if not nombre:
            raise FileNotFoundError("No se ingresó ningún archivo .csv.")
        ruta = Path(nombre)
        if not ruta.is_absolute():
            ruta = base_dir / ruta
        if ruta.exists() and ruta.is_file():
            return ruta
        print(f"No se encontró '{ruta}'. Intenta de nuevo.\n")


def resolver_ruta_csv(csv_arg: str | None, base_dir: Path, modo_interactivo: bool) -> Path:
    if csv_arg:
        ruta = Path(csv_arg.strip('"'))
        if not ruta.is_absolute():
            ruta = base_dir / ruta
        if not ruta.exists():
            raise FileNotFoundError(f"No se encontró el archivo CSV: {ruta}")
        return ruta

    if modo_interactivo:
        return seleccionar_csv_interactivo(base_dir)

    csvs = sorted(base_dir.glob("*.csv"))
    if not csvs:
        raise FileNotFoundError(f"No hay ningún archivo .csv en: {base_dir}")
    if len(csvs) > 1:
        raise ValueError(
            f"Hay varios archivos .csv en {base_dir}. Indica cuál usar pasando su nombre."
        )
    return csvs[0]


def validar_csv(ruta_csv: Path) -> list[ValidationResult]:
    carpeta = ruta_csv.parent
    resultados: list[ValidationResult] = []
    archivos_en_csv: set[str] = set()

    with ruta_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columnas_requeridas = {"Archivo", "MD5", "Fecha", "Bytes"}
        if not reader.fieldnames or not columnas_requeridas.issubset(set(reader.fieldnames)):
            raise ValueError(
                f"El CSV debe contener las columnas {sorted(columnas_requeridas)}. "
                f"Encontradas: {reader.fieldnames}"
            )

        for fila in reader:
            ruta_reportada = (fila.get("Archivo") or "").strip()
            if not ruta_reportada:
                continue

            nombre_archivo = ruta_reportada.replace("\\", "/").split("/")[-1].strip()
            if not nombre_archivo.lower().endswith(".txt"):
                continue

            clave_nombre = nombre_archivo.lower()
            archivos_en_csv.add(clave_nombre)

            md5_esperado = (fila.get("MD5") or "").strip().lower()
            fecha = (fila.get("Fecha") or "").strip()
            bytes_csv = (fila.get("Bytes") or "").strip()

            archivo_local = carpeta / nombre_archivo
            if not archivo_local.exists() or not archivo_local.is_file():
                resultados.append(
                    ValidationResult(
                        archivo=nombre_archivo,
                        fecha=fecha or "-",
                        bytes_info=bytes_csv or "-",
                        md5_esperado=md5_esperado or "-",
                        md5_actual="-",
                        estado="MISSING",
                    )
                )
                continue

            md5_actual = calcular_md5(archivo_local)
            estado = "OK" if md5_actual == md5_esperado else "MISMATCH"
            resultados.append(
                ValidationResult(
                    archivo=nombre_archivo,
                    fecha=fecha or "-",
                    bytes_info=bytes_csv or str(archivo_local.stat().st_size),
                    md5_esperado=md5_esperado or "-",
                    md5_actual=md5_actual,
                    estado=estado,
                )
            )

    # Detectar archivos .txt en la carpeta que NO aparecen en el CSV
    txt_en_carpeta = sorted(
        [
            p
            for p in carpeta.iterdir()
            if p.is_file() and p.suffix.lower() == ".txt" and p.name.lower() not in archivos_en_csv
        ],
        key=lambda p: p.name.lower(),
    )

    for extra_path in txt_en_carpeta:
        resultados.append(
            ValidationResult(
                archivo=extra_path.name,
                fecha="-",
                bytes_info=str(extra_path.stat().st_size),
                md5_esperado="No reportado en CSV",
                md5_actual=calcular_md5(extra_path),
                estado="EXTRA",
            )
        )

    return resultados


def imprimir_consola(ruta_csv: Path, resultados: list[ValidationResult]) -> None:
    total = len(resultados)
    ok_count = sum(1 for r in resultados if r.estado == "OK")
    mismatch_count = sum(1 for r in resultados if r.estado == "MISMATCH")
    missing_count = sum(1 for r in resultados if r.estado == "MISSING")
    extra_count = sum(1 for r in resultados if r.estado == "EXTRA")

    if HAS_RICH:
        console = Console()
        tabla = Table(
            title=f"Validación MD5 (.txt) — {ruta_csv.name}",
            box=box.ROUNDED,
            header_style="bold cyan",
            show_lines=False,
        )
        tabla.add_column("Archivo", style="bold")
        tabla.add_column("Fecha", justify="center")
        tabla.add_column("Bytes", justify="right")
        tabla.add_column("MD5 CSV", style="dim")
        tabla.add_column("MD5 Real")
        tabla.add_column("Estado", justify="center")

        for r in resultados:
            if r.estado == "OK":
                badge = "[bold green]✔ OK[/bold green]"
                actual_fmt = f"[green]{r.md5_actual}[/green]"
            elif r.estado == "MISMATCH":
                badge = "[bold red]✘ MD5 NO COINCIDE[/bold red]"
                actual_fmt = f"[bold red]{r.md5_actual}[/bold red]"
            elif r.estado == "MISSING":
                badge = "[bold yellow]! NO ENCONTRADO[/bold yellow]"
                actual_fmt = "[yellow]No existe en carpeta[/yellow]"
            else:  # EXTRA
                badge = "[bold magenta]✚ EXTRA (NO EN CSV)[/bold magenta]"
                actual_fmt = f"[magenta]{r.md5_actual}[/magenta]"

            tabla.add_row(
                r.archivo,
                r.fecha,
                r.bytes_info,
                r.md5_esperado,
                actual_fmt,
                badge,
            )

        console.print()
        console.print(tabla)

        alertas: list[str] = []
        if mismatch_count:
            alertas.append(f"[bold red]ALERTA: {mismatch_count} archivo(s) con MD5 distinto al CSV[/bold red]")
        if extra_count:
            alertas.append(f"[bold magenta]ALERTA: {extra_count} archivo(s) .txt extra en carpeta no listados en el CSV[/bold magenta]")
        if missing_count:
            alertas.append(f"[bold yellow]AVISO: {missing_count} archivo(s) del CSV no encontrados en la carpeta[/bold yellow]")

        resumen = (
            f"Total analizados: [bold]{total}[/bold]  |  "
            f"[bold green]Coinciden MD5 (OK): {ok_count}[/bold green]  |  "
            f"[bold red]No coinciden MD5: {mismatch_count}[/bold red]  |  "
            f"[bold magenta]Extra (no en CSV): {extra_count}[/bold magenta]  |  "
            f"[bold yellow]No encontrados: {missing_count}[/bold yellow]"
        )
        if alertas:
            resumen += "\n" + "  •  ".join(alertas)

        console.print(Panel(resumen, title="Resumen de Validación", border_style="blue"))
    else:
        print(f"\n=== Validación MD5 (.txt) — {ruta_csv.name} ===")
        for r in resultados:
            marca = {
                "OK": "[OK]",
                "MISMATCH": "[MD5 NO COINCIDE]",
                "MISSING": "[NO ENCONTRADO]",
                "EXTRA": "[EXTRA NO EN CSV]",
            }[r.estado]
            print(
                f"{marca:20} {r.archivo:<26} | Fecha: {r.fecha:<10} | "
                f"CSV: {r.md5_esperado:<32} | Real: {r.md5_actual}"
            )
        print(
            f"\nResumen -> Total: {total} | OK: {ok_count} | "
            f"MD5 no coincide: {mismatch_count} | Extra: {extra_count} | Faltantes: {missing_count}\n"
        )


def _cargar_fuentes() -> tuple[ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont]:
    candidatos_regular = [
        Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts" / "segoeui.ttf",
        Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    candidatos_bold = [
        Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts" / "segoeuib.ttf",
        Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts" / "arialbd.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    candidatos_mono = [
        Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts" / "consola.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    ]

    reg_path = next((p for p in candidatos_regular if p.exists()), None)
    bold_path = next((p for p in candidatos_bold if p.exists()), reg_path)
    mono_path = next((p for p in candidatos_mono if p.exists()), reg_path)

    if reg_path:
        return (
            ImageFont.truetype(str(bold_path), 19),
            ImageFont.truetype(str(reg_path), 14),
            ImageFont.truetype(str(mono_path), 13),
        )

    fallback = ImageFont.load_default()
    return fallback, fallback, fallback


def generar_imagen_reporte(
    ruta_csv: Path, resultados: list[ValidationResult], salida_png: Path
) -> None:
    if not HAS_PIL:
        raise RuntimeError("Pillow no está instalado. Instálalo con: pip install pillow")

    font_title, font_ui, font_mono = _cargar_fuentes()

    ok_c = sum(1 for r in resultados if r.estado == "OK")
    mis_c = sum(1 for r in resultados if r.estado == "MISMATCH")
    ext_c = sum(1 for r in resultados if r.estado == "EXTRA")
    req_c = sum(1 for r in resultados if r.estado == "MISSING")

    alerta_banner = (mis_c > 0) or (ext_c > 0) or (req_c > 0)
    banner_h = 38 if alerta_banner else 0

    header_block_h = 142 + banner_h
    row_h = 36
    footer_h = 44
    width = 1380
    height = header_block_h + max(1, len(resultados)) * row_h + footer_h

    # Paleta clara y amigable
    page_bg = (244, 247, 250)
    card_bg = (255, 255, 255)
    border_clr = (218, 224, 231)
    header_tbl_bg = (232, 238, 245)
    row_alt_bg = (249, 251, 253)

    txt_primary = (24, 32, 42)
    txt_secondary = (92, 105, 122)

    ok_bg, ok_fg = (224, 247, 232), (18, 122, 58)
    mis_bg, mis_fg = (254, 226, 226), (185, 28, 28)
    ext_bg, ext_fg = (243, 232, 255), (126, 34, 206)
    req_bg, req_fg = (254, 243, 199), (161, 98, 7)

    img = Image.new("RGB", (width, height), page_bg)
    draw = ImageDraw.Draw(img)

    # Encabezado superior claro
    draw.rounded_rectangle([24, 18, width - 24, 88], radius=10, fill=card_bg, outline=border_clr, width=1)
    draw.text((42, 28), f"Reporte de Validación MD5 — {ruta_csv.name}", fill=txt_primary, font=font_title)
    draw.text((42, 56), f"Carpeta analizada: {ruta_csv.parent}", fill=txt_secondary, font=font_ui)

    # Tarjetas de resumen
    cards = [
        ("Total .txt", str(len(resultados)), (235, 242, 252), (29, 78, 216)),
        ("Coinciden MD5 (OK)", str(ok_c), ok_bg, ok_fg),
        ("No coinciden MD5", str(mis_c), mis_bg, mis_fg),
        ("Extra (no en CSV)", str(ext_c), ext_bg, ext_fg),
        ("No encontrados", str(req_c), req_bg, req_fg),
    ]
    card_w = (width - 48 - 12 * (len(cards) - 1)) // len(cards)
    card_y0, card_y1 = 98, 146
    for i, (label, val, c_bg, c_fg) in enumerate(cards):
        x0 = 24 + i * (card_w + 12)
        x1 = x0 + card_w
        draw.rounded_rectangle([x0, card_y0, x1, card_y1], radius=8, fill=c_bg, outline=border_clr, width=1)
        draw.text((x0 + 14, card_y0 + 12), f"{label}:", fill=txt_primary, font=font_ui)
        draw.text((x0 + card_w - 46, card_y0 + 11), val, fill=c_fg, font=font_title)

    cur_y = 156
    if alerta_banner:
        partes_alerta: list[str] = []
        if mis_c:
            partes_alerta.append(f"{mis_c} archivo(s) con MD5 distinto al reportado en el CSV")
        if ext_c:
            partes_alerta.append(f"{ext_c} archivo(s) .txt extra en la carpeta que no están en el CSV")
        if req_c:
            partes_alerta.append(f"{req_c} archivo(s) del CSV que no existen en la carpeta")

        draw.rounded_rectangle([24, cur_y, width - 24, cur_y + 30], radius=6, fill=mis_bg, outline=(252, 165, 165), width=1)
        draw.text((38, cur_y + 7), "ATENCIÓN — " + "  |  ".join(partes_alerta), fill=mis_fg, font=font_ui)
        cur_y += 38

    # Cabecera de tabla
    cols_x = [36, 265, 370, 465, 735, 1005, 1185]
    headers = ["Archivo", "Fecha", "Bytes", "MD5 en CSV", "MD5 del Archivo", "Estado", "Observación"]

    draw.rectangle([24, cur_y, width - 24, cur_y + 30], fill=header_tbl_bg)
    for x, h_text in zip(cols_x, headers):
        draw.text((x, cur_y + 7), h_text, fill=txt_primary, font=font_ui)

    rows_start_y = cur_y + 34
    for idx, r in enumerate(resultados):
        y = rows_start_y + idx * row_h
        bg = card_bg if idx % 2 == 0 else row_alt_bg
        draw.rectangle([24, y, width - 24, y + row_h - 2], fill=bg)

        if r.estado == "OK":
            st_label, st_bg, st_fg = "OK", ok_bg, ok_fg
            obs = "MD5 coincide"
        elif r.estado == "MISMATCH":
            st_label, st_bg, st_fg = "MD5 NO COINCIDE", mis_bg, mis_fg
            obs = "Diferencia en hash MD5"
        elif r.estado == "MISSING":
            st_label, st_bg, st_fg = "NO ENCONTRADO", req_bg, req_fg
            obs = "Insumo faltante"# Falta en la carpeta
        else:
            st_label, st_bg, st_fg = "EXTRA (NO EN CSV)", ext_bg, ext_fg
            obs = "No figura en el CSV"

        draw.text((cols_x[0], y + 9), r.archivo[:28], fill=txt_primary, font=font_ui)
        draw.text((cols_x[1], y + 9), r.fecha, fill=txt_secondary, font=font_mono)
        draw.text((cols_x[2], y + 9), r.bytes_info, fill=txt_secondary, font=font_mono)
        draw.text((cols_x[3], y + 9), r.md5_esperado, fill=txt_secondary, font=font_mono)
        draw.text(
            (cols_x[4], y + 9),
            r.md5_actual,
            fill=mis_fg if r.estado == "MISMATCH" else txt_primary,
            font=font_mono,
        )

        # Etiqueta de estado
        draw.rounded_rectangle([cols_x[5] - 4, y + 5, cols_x[6] - 12, y + row_h - 7], radius=5, fill=st_bg)
        draw.text((cols_x[5] + 4, y + 9), st_label, fill=st_fg, font=font_ui)

        draw.text((cols_x[6], y + 9), obs, fill=st_fg if r.estado != "OK" else txt_secondary, font=font_ui)

    # Pie
    y_foot = height - footer_h + 12
    # draw.text(
    #     (28, y_foot),
    #     "Generado por validar_MD5 — Solo se evalúan archivos con extensión .txt",
    #     fill=txt_secondary,
    #     font=font_ui,
    # )

    img.save(salida_png)


def pausar_si_aplica(pausar: bool) -> None:
    if pausar:
        try:
            input("\nPresiona Enter para salir...")
        except EOFError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Valida el MD5 reportado en un CSV contra los archivos .txt de la misma carpeta."
    )
    parser.add_argument(
        "csv_file",
        nargs="?",
        help="Ruta al archivo .csv (si se omite al abrir el .exe, se solicita de forma interactiva).",
    )
    parser.add_argument(
        "-i",
        "--imagen",
        nargs="?",
        const=DEFAULT_IMAGE_NAME,
        metavar="SALIDA.PNG",
        help=f"Genera una imagen PNG con el reporte (por defecto: {DEFAULT_IMAGE_NAME}).",
    )
    args = parser.parse_args()

    modo_interactivo = args.csv_file is None
    base_dir = obtener_directorio_base()

    try:
        ruta_csv = resolver_ruta_csv(args.csv_file, base_dir, modo_interactivo)
        resultados = validar_csv(ruta_csv)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        pausar_si_aplica(modo_interactivo)
        return 1

    imprimir_consola(ruta_csv, resultados)

    generar_img = bool(args.imagen)
    nombre_img = args.imagen or DEFAULT_IMAGE_NAME

    if modo_interactivo and not args.imagen and HAS_PIL:
        resp = (
            input(f"¿Deseas generar la imagen del reporte ({DEFAULT_IMAGE_NAME})? (s/N): ")
            .strip()
            .lower()
        )
        generar_img = resp in {"s", "si", "sí", "y", "yes"}

    if generar_img:
        salida_png = Path(nombre_img)
        if not salida_png.is_absolute():
            salida_png = ruta_csv.parent / salida_png
        try:
            generar_imagen_reporte(ruta_csv, resultados, salida_png)
            print(f"Imagen generada en: {salida_png}")
        except Exception as exc:
            print(f"No se pudo generar la imagen: {exc}", file=sys.stderr)

    pausar_si_aplica(modo_interactivo)
    return 0 if all(r.estado == "OK" for r in resultados) else 2


if __name__ == "__main__":
    raise SystemExit(main())


