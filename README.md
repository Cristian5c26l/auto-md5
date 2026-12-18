## Requisitos previos

* Tener instalado [uv](https://docs.astral.sh/uv/getting-started/installation/).

## Instalación

1. Clona este repositorio y entra en la carpeta del proyecto:
   ```bash
   git clone https://github.com/Cristian5c26l/auto-md5
   cd auto-md5
   ```

2. Instala las dependencias (esto creará automáticamente el entorno virtual `.venv` usando `uv.lock`):
   ```bash
   uv sync
   ```

## Ejecución

Para correr el proyecto sin necesidad de activar manualmente el entorno virtual, utiliza `uv run`:

```bash
uv validar_MD5.py
```

## Construcción

Para generar el equivalente de esta aplicación en su ejecutable .exe:

```bash
uv run --with pyinstaller --with rich --with pillow pyinstaller --onefile --console --name validar_MD5 validar_MD5.py
```

*(Nota: Si prefieres activar el entorno virtual de forma tradicional, puedes hacerlo con `source .venv/bin/activate` en Linux/macOS o `.venv\Scripts\activate` en Windows, y luego ejecutar `python validar_MD5.py`)*
