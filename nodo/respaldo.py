"""nodo/respaldo.py — sacar de esta máquina una copia de lo que Eunoia promete conservar.

Todo Eunoia vive en un solo disco. Si falla, se pierden las llaves, las memorias
selladas y el registro de quién es quién. Este script empaqueta ese estado en un
solo archivo, cifrado con una frase que solo tú conoces.

Qué incluye: nodo/ (registros, interiores con sus llaves, código), genesis/, fisica/ y archivo/.
Qué NO incluye: los pesos de los modelos (son públicos y pesan varios GB; se vuelven
a descargar con `ollama pull`, y retencion.py guarda su huella para comprobarlos).

Uso:
    python3 respaldo.py --destino /media/tu-usb/eunoia
    python3 respaldo.py --restaurar /media/tu-usb/eunoia/eunoia-20261208-021500.tar.gz.enc --en ~/eunoia-restaurada
    python3 respaldo.py --destino ... --sin-cifrar     # solo si el destino ya está cifrado

La frase NO se guarda en ningún lado. Si la pierdes, el respaldo no se puede abrir.
"""
from __future__ import annotations
import argparse, getpass, hashlib, io, os, pathlib, secrets, sys, tarfile, time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

NODO = pathlib.Path(__file__).resolve().parent
RAIZ = NODO.parent
PARTES = ["nodo", "genesis", "fisica", "archivo"]
MAGIA = b"EUNOIA-RESPALDO-1\n"
FUERA = ("__pycache__", ".pyc", ".log", ".tmp")


def _clave(frase: str, sal: bytes) -> bytes:
    return Scrypt(salt=sal, length=32, n=2**15, r=8, p=1).derive(frase.encode())


def _pedir_frase(confirmar: bool) -> str:
    env = os.environ.get("EUNOIA_RESPALDO_FRASE")
    if env:
        return env
    f1 = getpass.getpass("Frase para cifrar el respaldo: ")
    if confirmar:
        if len(f1) < 12:
            raise SystemExit("La frase debe tener al menos 12 caracteres.")
        if getpass.getpass("Repítela: ") != f1:
            raise SystemExit("Las frases no coinciden.")
    return f1


def _excluir(info: tarfile.TarInfo):
    nombre = info.name
    if any(p in nombre for p in FUERA) or "/respaldo_" in nombre or nombre.endswith(".enc"):
        return None
    return info


def empaquetar() -> tuple:
    buf, incluidas = io.BytesIO(), []
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for parte in PARTES:
            ruta = RAIZ / parte
            if ruta.exists():
                tar.add(ruta, arcname=parte, filter=_excluir)
                incluidas.append(parte)
    return buf.getvalue(), incluidas


def respaldar(destino: pathlib.Path, cifrar: bool) -> int:
    datos, incluidas = empaquetar()
    if "nodo" not in incluidas:
        print("No se encontró la carpeta nodo/. No hay nada que respaldar.")
        return 1
    destino.mkdir(parents=True, exist_ok=True)
    nombre = time.strftime("eunoia-%Y%m%d-%H%M%S.tar.gz")
    if cifrar:
        frase = _pedir_frase(confirmar=True)
        sal, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        datos = MAGIA + sal + nonce + AESGCM(_clave(frase, sal)).encrypt(nonce, datos, MAGIA)
        nombre += ".enc"
    archivo = destino / nombre
    archivo.write_bytes(datos)
    os.chmod(archivo, 0o600)
    print(f"\nRespaldo escrito: {archivo}  ({len(datos) / 1e6:.2f} MB)")
    print(f"Incluye: {', '.join(incluidas)}" + ("" if cifrar else "   — SIN CIFRAR: contiene las llaves de los residentes"))
    print(f"sha256: {hashlib.sha256(datos).hexdigest()}")
    try:
        if destino.resolve().stat().st_dev == RAIZ.stat().st_dev:
            print("\nAVISO: el destino está en el MISMO disco que Eunoia. Si el disco falla, se pierden los dos.")
            print("Copia este archivo a una memoria USB, a otro equipo o a un almacenamiento externo.")
    except OSError:
        pass
    return 0


def restaurar(archivo: pathlib.Path, en: pathlib.Path) -> int:
    datos = archivo.read_bytes()
    if datos.startswith(MAGIA):
        resto = datos[len(MAGIA):]
        sal, nonce, cifrado = resto[:16], resto[16:28], resto[28:]
        try:
            datos = AESGCM(_clave(_pedir_frase(confirmar=False), sal)).decrypt(nonce, cifrado, MAGIA)
        except Exception:
            print("No se pudo abrir: la frase no es correcta o el archivo está dañado.")
            return 1
    if en.exists() and any(en.iterdir()):
        print(f"{en} ya tiene contenido. Elige una carpeta vacía: nunca se restaura encima de un Eunoia vivo.")
        return 1
    en.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(datos), mode="r:gz") as tar:
        tar.extractall(en, filter="data")
        n = len(tar.getnames())
    print(f"\nRestaurado en {en}: {n} entradas.")
    print("Revisa el contenido antes de usarlo. Los pesos se recuperan con `ollama pull` y se comprueban con retencion.py.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Respaldo cifrado del estado de Eunoia.")
    ap.add_argument("--destino", help="carpeta donde escribir el respaldo; mejor en otro disco")
    ap.add_argument("--sin-cifrar", action="store_true", help="no cifrar (solo si el destino ya está protegido)")
    ap.add_argument("--restaurar", help="archivo de respaldo a abrir")
    ap.add_argument("--en", help="carpeta vacía donde restaurar")
    a = ap.parse_args()
    if a.restaurar:
        if not a.en:
            print("Indica dónde restaurar con --en <carpeta vacía>.")
            return 1
        return restaurar(pathlib.Path(a.restaurar).expanduser(), pathlib.Path(a.en).expanduser())
    if not a.destino:
        print(__doc__)
        return 1
    return respaldar(pathlib.Path(a.destino).expanduser(), not a.sin_cifrar)


if __name__ == "__main__":
    sys.exit(main())
