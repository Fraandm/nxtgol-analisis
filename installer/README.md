# Instalador de Windows

Este directorio contiene la configuración de **Inno Setup** para generar el
instalador de SofaScore.

## Generar el instalador

Desde la raíz del proyecto:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1
```

El script:

1. Compila el cliente y sincroniza `SofaScore.exe` en la raíz. Con `-SkipExe` omite la compilación y sincroniza desde la salida de Cargo si corresponde a la versión del proyecto. Si falta esa compilación, admite el portable de la raíz solo si coincide su versión.
2. Lee la versión desde `sofascore/__init__.py`.
3. Genera `dist-installer/SofaScore-Setup-<versión>.exe`.
4. Crea `dist-installer/SHA256SUMS.txt`.

## Probar el instalador

```powershell
powershell -ExecutionPolicy Bypass -File .\test_installer.ps1
```

La prueba instala en una carpeta temporal, inicia la copia instalada, comprueba
la API local, desinstala y limpia la carpeta.

## Instalación

- Instalación **por usuario**, sin permisos de administrador.
- Carpeta por defecto: `%LOCALAPPDATA%\Programs\SofaScore`.
- Crea acceso directo en el menú Inicio y, opcionalmente, en el escritorio.
- Incluye desinstalador.
- El historial y las preferencias en `%LOCALAPPDATA%\sofascore-gui` se conservan
  al desinstalar.

La firma Ed25519 de las actualizaciones protege el manifiesto y los hashes
de los archivos. Windows puede mostrar un aviso de SmartScreen porque los
ejecutables carecen de firma Authenticode.

## Releases automáticas

El flujo de GitHub Actions en `.github/workflows/release.yml` compila y prueba
los dos ejecutables en Windows. Al publicar una etiqueta estable que coincide
con la versión del proyecto, genera `update.json` mediante el secreto de Actions
`SOFASCORE_SIGNING_KEY` y adjunta los dos binarios, el manifiesto y las sumas.
La firma debe corresponder a la clave pública integrada en la versión anterior.
Una ejecución manual sin etiqueta solo genera artefactos de prueba.

Para la compilación local, instala las dependencias de `requirements.txt`.
`build_installer.ps1` genera el manifiesto si encuentra la clave local protegida
por Windows o la variable de entorno de firma. Evita regenerar la clave
y mezclar ejecutables de distintas compilaciones con el mismo manifiesto.

Ejemplo para la primera versión con actualizador integrado

```bash
git tag v2.1.0
git push origin v2.1.0
```
