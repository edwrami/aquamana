"""Arma el instalador SIAA_Instalador.exe (Python portátil + dependencias + SIAA). Uso (equipo técnico):

    python tools/empaquetar.py --python python-3.11.9-embed-amd64.zip --getpip get-pip.py --salida C:\\ruta

Para solo actualizar el programa reutilizando Python y paquetes de un SIAA.zip anterior (sin internet):

    python tools/empaquetar.py --reusar C:\\ruta\\SIAA.zip --salida C:\\ruta
"""
import argparse
import shutil
import subprocess
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
EMPAQUE = RAIZ / "tools" / "empaque"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--python")
    ap.add_argument("--getpip")
    ap.add_argument("--reusar", help="SIAA.zip anterior: se reutiliza su carpeta python (con los paquetes)")
    ap.add_argument("--salida", required=True)
    a = ap.parse_args()
    if not a.reusar and not (a.python and a.getpip):
        ap.error("indique --python y --getpip, o --reusar")
    salida = Path(a.salida)
    build = salida / "build"
    siaa = build / "SIAA"
    if build.exists():
        shutil.rmtree(build)
    if a.reusar:
        with zipfile.ZipFile(a.reusar) as z:
            z.extractall(build, [n for n in z.namelist() if n.startswith("SIAA/python/")])
        # agrega solo lo que falte de requirements.txt (librerías nuevas desde el paquete anterior)
        import os
        os.environ["PYTHONNOUSERSITE"] = "1"
        subprocess.run([str(siaa / "python" / "python.exe"), "-m", "pip", "install", "-q", "--no-warn-script-location",
                        "-r", str(RAIZ / "requirements.txt")], check=True)
    else:
        (siaa / "python").mkdir(parents=True)
        zipfile.ZipFile(a.python).extractall(siaa / "python")
        pth = next((siaa / "python").glob("python*._pth"))
        pth.write_text(pth.read_text().replace("#import site", "import site") + "Lib\\site-packages\n..\\app\n")
        py = siaa / "python" / "python.exe"
        import os
        os.environ["PYTHONNOUSERSITE"] = "1"  # que no use paquetes instalados en el computador del técnico
        subprocess.run([str(py), a.getpip, "--no-warn-script-location", "-q"], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--no-warn-script-location", "--ignore-installed", "-r",
                        str(RAIZ / "requirements.txt")], check=True)
    # solo los archivos versionados en git: nunca viajan claves, bases de datos ni archivos locales
    archivos = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.split("\n")
    for f in filter(None, archivos):
        if f.startswith(("app_android/", "app_recoleccion/", "tools/")):
            continue
        destino = siaa / "app" / f
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / f, destino)
    for nombre in ("SIAA.bat", "permisos.bat"):
        shutil.copy2(EMPAQUE / nombre, siaa / nombre)
    zip_siaa = salida / "paquete" / "SIAA.zip"
    zip_siaa.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_siaa, "w", zipfile.ZIP_DEFLATED) as z:
        for f in siaa.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(build))
    shutil.copy2(EMPAQUE / "instalar.bat", zip_siaa.parent / "instalar.bat")
    exe = salida / "SIAA_Instalador.exe"
    sed = salida / "siaa.sed"
    sed.write_text(f"""[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=¿Desea instalar SIAA en este computador?
DisplayLicense=
FinishMessage=
TargetName={exe}
FriendlyName=Instalación de SIAA - ERAsoft
AppLaunched=cmd.exe /c .\\instalar.bat
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="instalar.bat"
FILE1="SIAA.zip"
[SourceFiles]
SourceFiles0={zip_siaa.parent}\\
[SourceFiles0]
%FILE0%=
%FILE1%=
""", encoding="cp1252")
    subprocess.run([r"C:\Windows\SysWOW64\iexpress.exe", "/N", "/Q", str(sed)], check=True)
    print("Instalador:", exe, round(exe.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
