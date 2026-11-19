"""Current-user Windows DPAPI protection. Never fall back to plaintext."""
import base64
import ctypes
import os
from ctypes import wintypes


def _crypt(data: bytes, *, decrypt: bool) -> bytes:
    if os.name != "nt":
        raise RuntimeError("密钥缓存需要 Windows DPAPI，不能保存为明文。")

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = Blob()
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    # UI_FORBIDDEN; deliberately omit LOCAL_MACHINE to bind to the current user.
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise RuntimeError("Windows DPAPI 操作失败；请确认使用原 Windows 账户和电脑。")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel32.LocalFree(ctypes.cast(result.data, ctypes.c_void_p))


def protect_key(key: str) -> str:
    return base64.b64encode(_crypt(key.encode("utf-8"), decrypt=False)).decode("ascii")


def unprotect_key(value: str) -> str:
    try:
        return _crypt(base64.b64decode(value, validate=True), decrypt=True).decode("utf-8")
    except Exception as exc:
        raise RuntimeError("无法解密 key 缓存，已保留原文件；请使用原 Windows 账户或清除缓存后重新输入。") from exc
