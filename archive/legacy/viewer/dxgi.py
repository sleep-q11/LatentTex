"""Windows DXGI 1.4 process-local usage. No system-wide free-memory estimates."""
import ctypes as ct
from uuid import UUID

PTR = ct.c_void_p
UINT = ct.c_uint32


class Info(ct.Structure):
    _fields_ = [(name, ct.c_uint64) for name in ('budget','usage','available','reservation')]


def guid(value):
    return (ct.c_ubyte*16).from_buffer_copy(UUID(value).bytes_le)


def call(obj, slot, *types, result=ct.c_long):
    table = ct.cast(obj, ct.POINTER(ct.POINTER(PTR))).contents
    return ct.WINFUNCTYPE(result, PTR, *types)(table[slot])


def release(obj):
    call(obj,2,result=UINT)(obj)


def check(hr):
    if hr<0:
        raise OSError(f'DXGI call failed {hr & 0xffffffff:#x}')


class Memory:
    """Select the adapter by DXGI_ADAPTER_DESC description in the GL renderer."""
    def __init__(self, renderer):
        self.lib = ct.WinDLL('dxgi')
        factory = PTR()
        iid = guid('7b7166ec-21c7-44ae-b21a-c9ae321ae369')
        check(self.lib.CreateDXGIFactory(ct.byref(iid),ct.byref(factory)))
        try:
            for index in range(32):
                a = PTR()
                hr = call(factory,7,UINT,ct.POINTER(PTR))(factory,index,ct.byref(a))
                if hr & 0xffffffff == 0x887a0002:
                    break
                check(hr)
                try:
                    # DXGI_ADAPTER_DESC starts with WCHAR Description[128].
                    desc = ct.create_unicode_buffer(256)
                    check(call(a,8,PTR)(a,ct.byref(desc)))
                    if desc.value and desc.value in renderer:
                        self.name = desc.value
                        self.adapter = PTR()
                        iid = guid('645967a4-1392-4310-a798-8053ce3e93fd')
                        check(call(a,0,PTR,PTR)(a,ct.byref(iid),ct.byref(self.adapter)))
                        self.query = call(self.adapter,14,UINT,UINT,ct.POINTER(Info))
                        return
                finally:
                    release(a)
        finally:
            release(factory)
        raise RuntimeError('No DXGI adapter matching '+renderer)

    def read(self):
        info = Info()
        check(self.query(self.adapter,0,0,ct.byref(info)))
        return info

    def close(self):
        release(self.adapter)
